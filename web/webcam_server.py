import atexit
import base64
import io
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from typing import Optional

import cv2
import qrcode
from flask import Flask, Response, jsonify, render_template, request

# Ensure project root is importable when running from web/
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from core.evaluation_engine import EvaluationEngine
from infrastructure.database.exercise_repository import ExerciseRepository
from infrastructure.pose.mediapipe_pose import MediaPipePose
from services.feedback_manager import FeedbackManager
from services.tts_service import TTSUnavailableError, synthesize_speech_mp3

app = Flask(__name__)

_camera_lock = threading.Lock()
_camera: Optional[cv2.VideoCapture] = None

_analysis_lock = threading.Lock()
_pose_model: Optional[MediaPipePose] = None
_evaluation_engine: Optional[EvaluationEngine] = None
_feedback_manager: Optional[FeedbackManager] = None

_exercise_name = "Standard Push-Up"
_latest_stats = {
    "status": "idle",
    "exercise": _exercise_name,
    "user_id": None,
    "target_reps": 0,
    "target_sets": 0,
    "rest_seconds": 0,
    "current_set": 0,
    "completed_sets": 0,
    "is_resting": False,
    "rest_remaining": 0.0,
    "phase": "stand",
    "reps": 0,
    "reps_correct": 0,
    "reps_incorrect": 0,
    "correction": "No correction",
}

_workout_state = {
    "active": False,
    "user_id": None,
    "target_reps": 0,
    "target_sets": 0,
    "rest_seconds": 0,
    "completed_sets": 0,
    "rest_until": None,
}


def ensure_squat_exists(repo: ExerciseRepository) -> None:
    """Auto-migrate Squat from config if it is missing in MongoDB."""
    existing = repo.get_exercise_by_name("Squat")
    if existing:
        return

    try:
        from scripts.migrate_squat import migrate_squat

        status = migrate_squat()
        if status != 0:
            print("[WARN] Auto-migration for Squat failed.")
    except Exception as exc:
        print(f"[WARN] Unable to auto-migrate Squat: {exc}")


def list_available_exercises() -> list[str]:
    """Fetch exercise names from MongoDB."""
    repo = ExerciseRepository()
    ensure_squat_exists(repo)
    exercises = repo.get_all_exercises()
    names = [ex.get("name") for ex in exercises if ex.get("name")]
    return sorted(names)


def init_analysis_pipeline() -> None:
    """Initialize pose + evaluation pipeline for the selected exercise."""
    global _pose_model
    global _evaluation_engine
    global _feedback_manager

    with _analysis_lock:
        if _pose_model is not None and _evaluation_engine is not None and _feedback_manager is not None:
            return

        repo = ExerciseRepository()
        exercise_config = repo.get_exercise_by_name(_exercise_name)
        if not exercise_config:
            raise RuntimeError(f"Exercice introuvable en base: {_exercise_name}")

        rules = []
        for rule_id in exercise_config.get("rule_ids", []):
            rule = repo.get_rule_by_id(rule_id)
            if rule is not None:
                rules.append(rule)

        _pose_model = MediaPipePose(
            min_detection_confidence=0.7,
            min_tracking_confidence=0.5,
            smoothing_factor=0.5,
        )
        _evaluation_engine = EvaluationEngine(exercise_config=exercise_config, rules=rules)
        _feedback_manager = FeedbackManager(exercise_name=_exercise_name)
        _feedback_manager.audio_enabled = False


def switch_exercise(new_exercise: str) -> None:
    """Switch current exercise and reset analysis modules."""
    global _exercise_name
    global _pose_model
    global _evaluation_engine
    global _feedback_manager
    global _latest_stats

    with _analysis_lock:
        _exercise_name = new_exercise
        _pose_model = None
        _evaluation_engine = None
        _feedback_manager = None
        _latest_stats = {
            "status": "idle",
            "exercise": _exercise_name,
            "user_id": None,
            "target_reps": 0,
            "target_sets": 0,
            "rest_seconds": 0,
            "current_set": 0,
            "completed_sets": 0,
            "is_resting": False,
            "rest_remaining": 0.0,
            "phase": "stand",
            "reps": 0,
            "reps_correct": 0,
            "reps_incorrect": 0,
            "correction": "No correction",
        }


def _rest_info() -> tuple[bool, float]:
    rest_until = _workout_state.get("rest_until")
    if rest_until is None:
        return False, 0.0

    remaining = max(0.0, float(rest_until) - time.monotonic())
    if remaining <= 0:
        _workout_state["rest_until"] = None
        return False, 0.0
    return True, round(remaining, 1)


def _build_idle_stats() -> dict:
    return {
        "status": "idle",
        "exercise": _exercise_name,
        "user_id": _workout_state.get("user_id"),
        "target_reps": int(_workout_state.get("target_reps") or 0),
        "target_sets": int(_workout_state.get("target_sets") or 0),
        "rest_seconds": int(_workout_state.get("rest_seconds") or 0),
        "current_set": 0,
        "completed_sets": int(_workout_state.get("completed_sets") or 0),
        "is_resting": False,
        "rest_remaining": 0.0,
        "phase": "stand",
        "reps": 0,
        "reps_correct": 0,
        "reps_incorrect": 0,
        "correction": "Click Start Workout",
    }


def _build_running_stats() -> dict:
    is_resting, rest_remaining = _rest_info()
    return {
        "status": "running",
        "exercise": _exercise_name,
        "user_id": _workout_state.get("user_id"),
        "target_reps": int(_workout_state.get("target_reps") or 0),
        "target_sets": int(_workout_state.get("target_sets") or 0),
        "rest_seconds": int(_workout_state.get("rest_seconds") or 0),
        "current_set": 1,
        "completed_sets": int(_workout_state.get("completed_sets") or 0),
        "is_resting": is_resting,
        "rest_remaining": rest_remaining,
        "phase": "stand",
        "reps": 0,
        "reps_correct": 0,
        "reps_incorrect": 0,
        "correction": "Move into frame",
    }


def get_camera() -> cv2.VideoCapture:
    """Lazily initialize the webcam and return the capture instance."""
    global _camera
    with _camera_lock:
        if _camera is None:
            _camera = cv2.VideoCapture(0)
            if not _camera.isOpened():
                raise RuntimeError("Impossible d'ouvrir la webcam (camera 0)")
        return _camera


def release_camera() -> None:
    """Release webcam resources when the server stops."""
    global _camera
    with _camera_lock:
        if _camera is not None:
            _camera.release()
            _camera = None


def frame_generator():
    """Yield analyzed exercise frames as MJPEG stream."""
    global _latest_stats

    while True:
        try:
            cap = get_camera()
        except RuntimeError:
            # Return a tiny pause so browser retries instead of busy looping.
            import time
            time.sleep(0.2)
            continue

        ok, frame = cap.read()
        if not ok:
            continue

        if _pose_model is None or _evaluation_engine is None or _feedback_manager is None:
            try:
                init_analysis_pipeline()
            except RuntimeError:
                continue

        pose_model = _pose_model
        evaluation_engine = _evaluation_engine
        feedback_manager = _feedback_manager

        if pose_model is None or evaluation_engine is None or feedback_manager is None:
            continue

        keypoints = pose_model.process_frame(frame)
        correction = "No correction"
        phase = "stand"
        reps = 0
        reps_correct = 0
        reps_incorrect = 0

        if keypoints and _workout_state.get("active", False):
            result = evaluation_engine.evaluate_frame(keypoints)
            evaluation = result.get("evaluation", {})
            errors = evaluation.get("errors", [])
            passed = bool(evaluation.get("passed", True))

            phase = str(result.get("phase", "stand"))
            reps = int(result.get("rep_count", 0))
            reps_correct = int(result.get("rep_correct", 0))
            reps_incorrect = int(result.get("rep_incorrect", 0))

            target_reps = int(_workout_state.get("target_reps") or 0)
            target_sets = int(_workout_state.get("target_sets") or 0)
            rest_seconds = int(_workout_state.get("rest_seconds") or 0)

            completed_sets = 0
            current_set = 1 if target_sets > 0 else 0
            if target_reps > 0:
                completed_sets = min(target_sets, reps // target_reps)
                current_set = min(target_sets, (reps // target_reps) + 1)

            previous_completed = int(_workout_state.get("completed_sets") or 0)
            if completed_sets > previous_completed and completed_sets < target_sets and rest_seconds > 0:
                _workout_state["rest_until"] = time.monotonic() + rest_seconds

            _workout_state["completed_sets"] = completed_sets
            is_resting, rest_remaining = _rest_info()

            if errors:
                correction = str(errors[0].get("message", "Fix your form"))

            output_frame = feedback_manager.create_feedback_frame(
                frame=frame,
                keypoints=keypoints,
                is_correct=passed,
                errors=errors,
                phase=phase,
            )

            _latest_stats = {
                "status": "running",
                "exercise": _exercise_name,
                "user_id": _workout_state.get("user_id"),
                "target_reps": target_reps,
                "target_sets": target_sets,
                "rest_seconds": rest_seconds,
                "current_set": current_set,
                "completed_sets": completed_sets,
                "is_resting": is_resting,
                "rest_remaining": rest_remaining,
                "phase": phase,
                "reps": reps,
                "reps_correct": reps_correct,
                "reps_incorrect": reps_incorrect,
                "correction": correction,
            }
        else:
            output_frame = frame.copy()
            cv2.putText(
                output_frame,
                "Pret - Cliquez sur Start Workout" if not _workout_state.get("active", False) else "Aucune pose detectee",
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 255, 255),
                2,
            )
            _latest_stats = _build_idle_stats() if not _workout_state.get("active", False) else _build_running_stats()

        cv2.putText(
            output_frame,
            f"{_exercise_name} | Reps: {reps}",
            (20, 28),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (255, 255, 255),
            2,
        )

        ok, buffer = cv2.imencode(".jpg", output_frame)
        if not ok:
            continue

        frame_bytes = buffer.tobytes()
        yield (
            b"--frame\r\n"
            b"Content-Type: image/jpeg\r\n\r\n" + frame_bytes + b"\r\n"
        )


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/video_feed")
def video_feed():
    return Response(
        frame_generator(),
        mimetype="multipart/x-mixed-replace; boundary=frame",
    )


@app.route("/exercises")
def exercises():
    try:
        names = list_available_exercises()
    except Exception as exc:
        return jsonify({"error": str(exc), "exercises": [], "current": _exercise_name}), 500

    return jsonify({"exercises": names, "current": _exercise_name})


@app.route("/select_exercise", methods=["POST"])
def select_exercise():
    payload = request.get_json(silent=True) or {}
    selected = str(payload.get("exercise_name") or "").strip()
    if not selected:
        return jsonify({"error": "exercise_name is required"}), 400

    names = list_available_exercises()
    if selected not in names:
        return jsonify({"error": f"Exercice indisponible: {selected}", "exercises": names}), 400

    switch_exercise(selected)
    return jsonify({"ok": True, "current": selected})


@app.route("/stats")
def stats():
    if not _workout_state.get("active", False):
        return jsonify(_build_idle_stats())
    if _latest_stats.get("status") != "running":
        return jsonify(_build_running_stats())
    return jsonify(_latest_stats)


@app.route("/tts", methods=["POST"])
def text_to_speech():
    payload = request.get_json(silent=True) or {}
    message = str(payload.get("text") or "").strip()

    try:
        audio_bytes = synthesize_speech_mp3(message, lang="fr", slow=False)
    except ValueError as exc:
        return jsonify({"ok": False, "message": str(exc)}), 400
    except TTSUnavailableError as exc:
        return jsonify({"ok": False, "message": str(exc)}), 503
    except Exception as exc:
        return jsonify({"ok": False, "message": f"TTS generation failed: {exc}"}), 502

    return Response(
        audio_bytes,
        mimetype="audio/mpeg",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.route("/session/start", methods=["POST"])
def session_start():
    return workout_start()


@app.route("/session/stop", methods=["POST"])
def session_stop():
    return workout_stop()


@app.route("/ws/stats")
def ws_stats():
    return stats()


@app.route("/workout/start", methods=["POST"])
def workout_start():
    payload = request.get_json(silent=True) or {}

    exercise = str(payload.get("exercise") or "").strip()
    user_id = str(payload.get("user_id") or "").strip() or "anonymous"
    target_reps = int(payload.get("target_reps") or 0)
    target_sets = int(payload.get("target_sets") or 0)
    rest_seconds = int(payload.get("rest_seconds") or 0)

    if not exercise:
        return jsonify({"error": "exercise is required"}), 400
    if not user_id:
        return jsonify({"error": "user_id is required"}), 400
    if target_reps <= 0:
        return jsonify({"error": "target_reps must be > 0"}), 400
    if target_sets <= 0:
        return jsonify({"error": "target_sets must be > 0"}), 400
    if target_sets > 1 and rest_seconds <= 0:
        return jsonify({"error": "rest_seconds is required when target_sets > 1"}), 400

    names = list_available_exercises()
    if exercise not in names:
        return jsonify({"error": f"Exercice indisponible: {exercise}", "exercises": names}), 400

    switch_exercise(exercise)

    try:
        init_analysis_pipeline()
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 500

    if _evaluation_engine is not None:
        _evaluation_engine.reset()

    _workout_state["active"] = True
    _workout_state["user_id"] = user_id
    _workout_state["target_reps"] = target_reps
    _workout_state["target_sets"] = target_sets
    _workout_state["rest_seconds"] = rest_seconds
    _workout_state["completed_sets"] = 0
    _workout_state["rest_until"] = None

    global _latest_stats
    _latest_stats = {
        "status": "running",
        "exercise": exercise,
        "user_id": user_id,
        "target_reps": target_reps,
        "target_sets": target_sets,
        "rest_seconds": rest_seconds,
        "current_set": 1,
        "completed_sets": 0,
        "is_resting": False,
        "rest_remaining": 0.0,
        "phase": "stand",
        "reps": 0,
        "reps_correct": 0,
        "reps_incorrect": 0,
        "correction": "Move into frame",
    }

    return jsonify({
        "ok": True,
        "message": "Workout started",
        "exercise": exercise,
        "target_reps": target_reps,
        "target_sets": target_sets,
        "rest_seconds": rest_seconds,
        "user_id": user_id,
    })


@app.route("/workout/stop", methods=["POST"])
def workout_stop():
    _workout_state["active"] = False
    _workout_state["rest_until"] = None
    _workout_state["completed_sets"] = 0

    if _evaluation_engine is not None:
        _evaluation_engine.reset()

    global _latest_stats
    _latest_stats = _build_idle_stats()

    return jsonify({"ok": True, "message": "Workout stopped"})


@app.route("/generate_qrcode", methods=["POST"])
def generate_qrcode():
    payload = request.get_json(silent=True) or {}
    qr_text = (payload.get("text") or "").strip()

    if not qr_text:
        qr_text = request.host_url.rstrip("/") + "/"

    qr = qrcode.QRCode(version=1, box_size=4, border=2)
    qr.add_data(qr_text)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("utf-8")

    return jsonify({
        "text": qr_text,
        "qr_data_url": f"data:image/png;base64,{encoded}",
    })


@app.route("/generate_qrcode_mirror", methods=["POST"])
def generate_qrcode_mirror():
    """Call mirror API, extract sessionId, and generate QR code from it."""
    request_source = request.headers.get("X-QR-Request-Source", "").strip().lower()
    if request_source != "manual-button":
        return jsonify({"error": "QR generation is allowed only from the Generate Mirror QR button"}), 403

    mirror_url = "http://localhost:5000/api/mirror/generate"

    req = urllib.request.Request(
        mirror_url,
        data=b"{}",
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=8) as response:
            raw = response.read().decode("utf-8")
            payload = json.loads(raw) if raw else {}
    except urllib.error.URLError as exc:
        return jsonify({"error": f"Mirror API unreachable: {exc}"}), 502
    except json.JSONDecodeError:
        return jsonify({"error": "Mirror API returned invalid JSON"}), 502

    session_id = str(payload.get("sessionId") or "").strip()
    if not session_id:
        return jsonify({"error": "Mirror API did not return sessionId", "payload": payload}), 502

    qr = qrcode.QRCode(version=1, box_size=4, border=2)
    qr.add_data(session_id)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    encoded = base64.b64encode(buffer.getvalue()).decode("utf-8")

    return jsonify({
        "sessionId": session_id,
        "text": session_id,
        "qr_data_url": f"data:image/png;base64,{encoded}",
    })


atexit.register(release_camera)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5050, debug=False)
