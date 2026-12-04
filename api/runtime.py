import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import cv2

from core.evaluation_engine import EvaluationEngine
from infrastructure.camera.camera_stream import CameraStream
from infrastructure.database.exercise_repository import ExerciseRepository
from infrastructure.pose.mediapipe_pose import MediaPipePose
from services.feedback_manager import FeedbackManager

from api.session_store import SessionStore


class SessionRuntimeManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()

        self._camera: Optional[CameraStream] = None
        self._pose_model: Optional[MediaPipePose] = None
        self._evaluation_engine: Optional[EvaluationEngine] = None
        self._feedback_manager: Optional[FeedbackManager] = None

        self._session_store = SessionStore()
        self._session_id: Optional[str] = None
        self._session_started_at_monotonic: Optional[float] = None

        self._target_reps = 0
        self._target_sets = 0
        self._rest_seconds = 0
        self._completed_sets = 0
        self._rest_until_monotonic: Optional[float] = None
        self._latest_frame_jpeg: Optional[bytes] = None

        self._stats: Dict[str, Any] = {
            "status": "idle",
            "exercise": None,
            "session_id": None,
            "phase": "stand",
            "reps": 0,
            "reps_correct": 0,
            "reps_incorrect": 0,
            "target_reps": 0,
            "target_sets": 0,
            "current_set": 0,
            "completed_sets": 0,
            "rest_seconds": 0,
            "is_resting": False,
            "rest_remaining": 0.0,
            "errors": [],
            "last_update": datetime.now(timezone.utc).isoformat(),
        }

    def start_session(self, payload: Dict[str, Any]) -> str:
        with self._lock:
            if self.is_active():
                raise RuntimeError("A session is already running")

            exercise = payload["exercise"]
            repo = ExerciseRepository()
            exercise_config = repo.get_exercise_by_name(exercise)
            if not exercise_config:
                raise ValueError(f"Exercise not found: {exercise}")
            if not exercise_config.get("primary_joint") or not isinstance(
                exercise_config.get("phase_config"), dict
            ):
                raise ValueError(
                    f"Exercise '{exercise}' is not in the current runnable format. "
                    "Run scripts/sync_exercises.py and choose a configured exercise."
                )

            rules = []
            for rule_id in exercise_config.get("rule_ids", []):
                rule = repo.get_rule_by_id(rule_id)
                if rule is not None:
                    rules.append(rule)

            try:
                self._camera = CameraStream(camera_id=0, width=640, height=480)
                if not self._camera.start():
                    raise RuntimeError("Unable to start webcam")

                self._pose_model = MediaPipePose(
                    min_detection_confidence=0.7,
                    min_tracking_confidence=0.5,
                    smoothing_factor=0.5,
                )
                self._evaluation_engine = EvaluationEngine(
                    exercise_config=exercise_config, rules=rules
                )
                self._feedback_manager = FeedbackManager(exercise_name=exercise)
                self._feedback_manager.audio_enabled = False
                self._session_id = self._session_store.create_session(payload)
            except Exception:
                self._shutdown_pipeline()
                raise
            self._session_started_at_monotonic = time.monotonic()

            self._target_reps = int(payload["target_reps"])
            self._target_sets = int(payload["target_sets"])
            self._rest_seconds = int(payload.get("rest_seconds") or 0)
            self._completed_sets = 0
            self._rest_until_monotonic = None

            self._stats = {
                "status": "running",
                "exercise": exercise,
                "session_id": self._session_id,
                "phase": "stand",
                "reps": 0,
                "reps_correct": 0,
                "reps_incorrect": 0,
                "target_reps": self._target_reps,
                "target_sets": self._target_sets,
                "current_set": 1,
                "completed_sets": 0,
                "rest_seconds": self._rest_seconds,
                "is_resting": False,
                "rest_remaining": 0.0,
                "errors": [],
                "last_update": datetime.now(timezone.utc).isoformat(),
            }

            self._stop_event.clear()
            self._thread = threading.Thread(target=self._run_loop, daemon=True)
            self._thread.start()
            return self._session_id

    def stop_session(self) -> Dict[str, Any]:
        thread_to_join: Optional[threading.Thread] = None
        session_id: Optional[str] = None

        with self._lock:
            if not self.is_active():
                raise RuntimeError("No active session")
            self._stop_event.set()
            thread_to_join = self._thread
            session_id = self._session_id

        if thread_to_join is not None:
            thread_to_join.join(timeout=3.0)

        with self._lock:
            self._shutdown_pipeline()
            final_stats = dict(self._stats)
            final_stats["status"] = "stopped"
            final_stats["stopped_at"] = datetime.now(timezone.utc).isoformat()

            if self._session_started_at_monotonic is not None:
                final_stats["duration_seconds"] = round(
                    max(0.0, time.monotonic() - self._session_started_at_monotonic),
                    2,
                )

            self._stats = final_stats
            self._thread = None

            if session_id is None:
                raise RuntimeError("Session id missing during stop")

            self._session_store.stop_session(session_id, final_stats)
            self._session_id = None
            self._session_started_at_monotonic = None

            return final_stats

    def get_stats(self) -> Dict[str, Any]:
        with self._lock:
            stats = dict(self._stats)
            if stats.get("is_resting") and self._rest_until_monotonic is not None:
                remaining = max(0.0, self._rest_until_monotonic - time.monotonic())
                stats["rest_remaining"] = round(remaining, 1)
                if remaining <= 0:
                    stats["is_resting"] = False
                    stats["rest_remaining"] = 0.0
            return stats

    def get_latest_frame_jpeg(self) -> Optional[bytes]:
        with self._lock:
            return self._latest_frame_jpeg

    def is_active(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and not self._stop_event.is_set()

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            with self._lock:
                camera = self._camera
                pose_model = self._pose_model
                evaluation_engine = self._evaluation_engine
                feedback_manager = self._feedback_manager

            if camera is None or pose_model is None or evaluation_engine is None:
                break

            frame = camera.read()
            if frame is None:
                time.sleep(0.01)
                continue

            keypoints = pose_model.process_frame(frame)
            if not keypoints:
                self._update_rest_state_only()
                ok, buffer = cv2.imencode(".jpg", frame)
                if ok:
                    with self._lock:
                        self._latest_frame_jpeg = buffer.tobytes()
                continue

            result = evaluation_engine.evaluate_frame(keypoints)
            evaluation = result.get("evaluation", {})
            errors = evaluation.get("errors", [])
            is_correct = bool(evaluation.get("passed", True))
            status_label = None
            metrics = result.get("metrics", {})
            exercise_config = evaluation_engine.exercise_config
            if str(exercise_config.get("name", "")).strip().lower() == "squat":
                phase_config = exercise_config.get("phase_config", {})
                visibility_required = float(
                    phase_config.get("stand_visibility_min", 1.0)
                )
                if float(metrics.get("full_body_visible", 0.0)) < visibility_required:
                    status_label = "MOVE BACK"
                    is_correct = False
                    errors = [
                        {
                            "message": (
                                "Step back until your shoulders, hips, knees, and ankles "
                                "are visible in the frame."
                            ),
                            "severity": "medium",
                        }
                    ]

            reps = int(result.get("rep_count", 0))
            reps_correct = int(result.get("rep_correct", 0))
            reps_incorrect = int(result.get("rep_incorrect", 0))
            phase = str(result.get("phase", "stand"))

            self._update_set_and_rest(reps)

            with self._lock:
                current_set = min(self._target_sets, (reps // self._target_reps) + 1) if self._target_reps > 0 else 1
                self._stats.update(
                    {
                        "phase": phase,
                        "reps": reps,
                        "reps_correct": reps_correct,
                        "reps_incorrect": reps_incorrect,
                        "current_set": max(1, current_set),
                        "completed_sets": self._completed_sets,
                        "is_resting": self._is_resting_unlocked(),
                        "rest_remaining": self._rest_remaining_unlocked(),
                        "errors": errors,
                        "last_update": datetime.now(timezone.utc).isoformat(),
                    }
                )

            output_frame = frame
            if feedback_manager is not None:
                try:
                    output_frame = feedback_manager.create_feedback_frame(
                        frame=frame,
                        keypoints=keypoints,
                        is_correct=is_correct,
                        errors=errors,
                        phase=phase,
                        status_label=status_label,
                    )
                except Exception:
                    output_frame = frame

            ok, buffer = cv2.imencode(".jpg", output_frame)
            if ok:
                with self._lock:
                    self._latest_frame_jpeg = buffer.tobytes()

        with self._lock:
            self._shutdown_pipeline()

    def _update_set_and_rest(self, reps: int) -> None:
        with self._lock:
            if self._target_reps <= 0:
                return
            completed = reps // self._target_reps
            if completed > self._completed_sets:
                self._completed_sets = min(completed, self._target_sets)
                if self._completed_sets < self._target_sets and self._rest_seconds > 0:
                    self._rest_until_monotonic = time.monotonic() + self._rest_seconds

    def _update_rest_state_only(self) -> None:
        with self._lock:
            self._stats.update(
                {
                    "is_resting": self._is_resting_unlocked(),
                    "rest_remaining": self._rest_remaining_unlocked(),
                    "last_update": datetime.now(timezone.utc).isoformat(),
                }
            )

    def _is_resting_unlocked(self) -> bool:
        if self._rest_until_monotonic is None:
            return False
        if time.monotonic() >= self._rest_until_monotonic:
            self._rest_until_monotonic = None
            return False
        return True

    def _rest_remaining_unlocked(self) -> float:
        if self._rest_until_monotonic is None:
            return 0.0
        return round(max(0.0, self._rest_until_monotonic - time.monotonic()), 1)

    def _shutdown_pipeline(self) -> None:
        if self._camera is not None:
            self._camera.stop()
        self._camera = None
        self._pose_model = None
        self._evaluation_engine = None
        self._feedback_manager = None
        self._latest_frame_jpeg = None
