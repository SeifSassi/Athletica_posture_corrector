import unittest

from core.metric_engine import MetricEngine


class MetricEngineVisibilityTest(unittest.TestCase):
    def _keypoints(
        self,
        right_ankle_y: float = 390.0,
        left_knee_visibility: float = 1.0,
    ) -> dict:
        keypoints = {
            "left_shoulder": (180.0, 100.0),
            "right_shoulder": (260.0, 100.0),
            "left_hip": (190.0, 210.0),
            "right_hip": (250.0, 210.0),
            "left_knee": (190.0, 300.0),
            "right_knee": (250.0, 300.0),
            "left_ankle": (190.0, 390.0),
            "right_ankle": (250.0, right_ankle_y),
        }
        keypoints["_meta"] = {
            "frame_width": 440,
            "frame_height": 420,
            "visibility": {joint: 1.0 for joint in keypoints},
            "presence": {joint: 1.0 for joint in keypoints},
        }
        keypoints["_meta"]["visibility"]["left_knee"] = left_knee_visibility
        return keypoints

    def test_full_body_visible_when_required_joints_are_inside_frame(self):
        metrics = MetricEngine().compute_metrics(
            self._keypoints(),
            ["full_body_visible"],
        )

        self.assertEqual(1.0, metrics["full_body_visible"])

    def test_full_body_not_visible_when_required_joint_is_outside_frame(self):
        metrics = MetricEngine().compute_metrics(
            self._keypoints(right_ankle_y=430.0),
            ["full_body_visible"],
        )

        self.assertEqual(0.0, metrics["full_body_visible"])

    def test_side_view_accepts_one_confident_joint_per_lower_body_pair(self):
        metrics = MetricEngine().compute_metrics(
            self._keypoints(left_knee_visibility=0.05),
            ["full_body_visible"],
        )

        self.assertEqual("side", metrics["camera_view"])
        self.assertEqual(1.0, metrics["full_body_visible"])


if __name__ == "__main__":
    unittest.main()
