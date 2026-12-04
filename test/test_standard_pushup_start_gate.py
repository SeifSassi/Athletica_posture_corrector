import unittest

from core.phase_detector import PhaseDetector
from core.rep_counter import RepCounter


PHASE_CONFIG = {
    "stand_threshold": 160,
    "bottom_threshold": 95,
    "hysteresis_buffer": 5,
    "min_phase_frames": 1,
    "pushup_start_ready_frames_required": 2,
    "pushup_start_not_ready_frames_to_reset": 4,
    "pushup_start_full_body_visible_min": 1.0,
    "pushup_start_visible_joints_ratio_min": 1.0,
    "pushup_start_confident_visible_joints_ratio_min": 0.69,
    "pushup_start_visibility_confidence_min": 0.03,
    "pushup_start_visibility_confidence_avg_min": 0.60,
    "pushup_start_elbow_min": 150.0,
    "pushup_start_spine_min": 150.0,
    "pushup_start_hip_min": 145.0,
    "pushup_start_hip_max": 185.0,
    "pushup_start_body_horizontal_ratio_min": 0.65,
    "pushup_allow_front_view_horizontal_fallback": True,
    "pushup_start_hand_distance_min": 0.9,
    "pushup_start_hand_distance_max": 2.5,
    "pushup_start_shoulder_wrist_align_min": 0.0,
    "pushup_start_shoulder_wrist_align_max": 100.0,
    "pushup_start_stability_elbow_delta_max": 4.5,
    "pushup_start_stability_spine_delta_max": 4.5,
    "pushup_start_stability_hip_delta_max": 4.5,
    "pushup_start_stability_horizontal_delta_max": 0.08,
    "pushup_start_stability_hand_distance_delta_max": 0.08,
    "pushup_min_rep_frames": 5,
    "pushup_min_bottom_frames": 2,
    "pushup_subsequent_ready_frames_required": 1,
    "pushup_subseq_start_full_body_visible_min": 0.0,
    "pushup_subseq_start_visible_joints_ratio_min": 0.72,
    "pushup_subseq_start_confident_visible_joints_ratio_min": 0.45,
    "pushup_subseq_start_visibility_confidence_avg_min": 0.47,
    "pushup_subseq_start_body_horizontal_ratio_min": 0.55,
    "pushup_count_bottom_elbow_max": 107.0,
    "pushup_count_bottom_full_body_visible_min": 1.0,
    "pushup_count_bottom_visible_joints_ratio_min": 1.0,
    "pushup_count_bottom_confident_visible_joints_ratio_min": 0.69,
    "pushup_subseq_count_bottom_full_body_visible_min": 0.0,
    "pushup_subseq_count_bottom_visible_joints_ratio_min": 0.72,
    "pushup_subseq_count_bottom_confident_visible_joints_ratio_min": 0.45,
}


def exercise_config() -> dict:
    return {
        "name": "Standard Push-Up",
        "primary_joint": "elbow",
        "camera_orientation": "side",
        "phase_config": PHASE_CONFIG,
    }


def metrics(
    elbow: float = 160.0,
    horizontal: float = 0.9,
    full_body_visible: float = 1.0,
    visible_joints_ratio: float | None = None,
    confident_visible_joints_ratio: float | None = None,
    confidence_min: float | None = None,
    confidence_avg: float | None = None,
    camera_view: str = "side",
) -> dict:
    if visible_joints_ratio is None:
        visible_joints_ratio = full_body_visible
    if confident_visible_joints_ratio is None:
        confident_visible_joints_ratio = full_body_visible
    if confidence_min is None:
        confidence_min = 1.0 if full_body_visible else 0.0
    if confidence_avg is None:
        confidence_avg = 1.0 if full_body_visible else 0.0

    return {
        "full_body_visible": full_body_visible,
        "visible_joints_ratio": visible_joints_ratio,
        "confident_visible_joints_ratio": confident_visible_joints_ratio,
        "visibility_confidence_min": confidence_min,
        "visibility_confidence_avg": confidence_avg,
        "elbow_angle_left": elbow,
        "elbow_angle_right": elbow,
        "hip_angle": 170.0,
        "spine_angle": 170.0,
        "camera_view": camera_view,
        "body_horizontal_ratio": horizontal,
        "hand_distance": 1.1,
        "shoulder_wrist_alignment_left": 20.0,
        "shoulder_wrist_alignment_right": 20.0,
    }


class StandardPushupStartGateTest(unittest.TestCase):
    def test_phase_stays_stand_until_body_is_horizontal(self):
        detector = PhaseDetector(exercise_config(), [])

        for elbow in [160, 150, 130, 98, 130, 160]:
            phase = detector.detect_phase(metrics(elbow=elbow, horizontal=0.2))

        self.assertEqual("stand", phase)

    def test_phase_progresses_after_valid_initial_plank(self):
        detector = PhaseDetector(exercise_config(), [])
        detector.detect_phase(metrics(elbow=160))
        self.assertEqual("stand", detector.detect_phase(metrics(elbow=160)))
        self.assertEqual("down", detector.detect_phase(metrics(elbow=140)))
        self.assertEqual("down", detector.detect_phase(metrics(elbow=98)))
        self.assertEqual("bottom", detector.detect_phase(metrics(elbow=98)))

    def test_phase_accepts_front_view_initial_plank(self):
        detector = PhaseDetector(exercise_config(), [])
        detector.detect_phase(metrics(elbow=170, horizontal=0.02, camera_view="front"))
        self.assertEqual(
            "stand",
            detector.detect_phase(metrics(elbow=170, horizontal=0.02, camera_view="front")),
        )
        self.assertEqual(
            "down",
            detector.detect_phase(metrics(elbow=145, horizontal=0.02, camera_view="front")),
        )

    def test_counter_does_not_count_without_valid_initial_plank(self):
        counter = RepCounter(exercise_config(), [])

        for phase, elbow in [
            ("down", 140),
            ("bottom", 98),
            ("bottom", 98),
            ("up", 130),
            ("stand", 160),
        ]:
            counter.update(phase, True, metrics(elbow=elbow))

        self.assertEqual(0, counter.get_count())

    def test_counter_counts_after_valid_initial_plank(self):
        counter = RepCounter(exercise_config(), [])
        updates = [
            ("stand", 160),
            ("stand", 160),
            ("down", 140),
            ("down", 125),
            ("bottom", 98),
            ("bottom", 98),
            ("up", 130),
            ("up", 145),
            ("up", 150),
            ("up", 155),
            ("stand", 160),
        ]

        result = None
        for phase, elbow in updates:
            result = counter.update(phase, True, metrics(elbow=elbow))

        self.assertEqual((True, True), result)
        self.assertEqual(1, counter.get_count())
        self.assertEqual(1, counter.get_correct_count())

    def test_counter_uses_relaxed_visibility_after_valid_start(self):
        counter = RepCounter(exercise_config(), [])
        updates = [
            ("stand", metrics(elbow=170)),
            ("stand", metrics(elbow=170)),
            ("down", metrics(elbow=140)),
            (
                "bottom",
                metrics(
                    elbow=98,
                    full_body_visible=0.0,
                    visible_joints_ratio=0.85,
                    confident_visible_joints_ratio=0.55,
                    confidence_avg=0.55,
                ),
            ),
            (
                "bottom",
                metrics(
                    elbow=98,
                    full_body_visible=0.0,
                    visible_joints_ratio=0.85,
                    confident_visible_joints_ratio=0.55,
                    confidence_avg=0.55,
                ),
            ),
            ("up", metrics(elbow=140)),
            ("up", metrics(elbow=150)),
            ("up", metrics(elbow=155)),
            ("up", metrics(elbow=160)),
            ("stand", metrics(elbow=170)),
        ]

        result = None
        for phase, frame_metrics in updates:
            result = counter.update(phase, True, frame_metrics)

        self.assertEqual((True, True), result)
        self.assertEqual(1, counter.get_count())


if __name__ == "__main__":
    unittest.main()
