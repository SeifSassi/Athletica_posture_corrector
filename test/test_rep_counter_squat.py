import unittest

from core.rep_counter import RepCounter


class SquatRepCounterTest(unittest.TestCase):
    def _counter(self) -> RepCounter:
        return RepCounter(
            {
                "name": "Squat",
                "camera_orientation": "side",
                "phase_config": {
                    "stand_threshold": 140,
                    "bottom_threshold": 100,
                    "hysteresis_buffer": 5,
                },
            },
            [],
        )

    def _metrics(
        self,
        knee: float = 160,
        hip: float = 150,
        spine: float = 160,
        torso: float = 0.95,
        stance: float = 1.0,
    ) -> dict:
        return {
            "full_body_visible": 1.0,
            "knee_angle_avg": knee,
            "knee_angle_left": knee,
            "knee_angle_right": knee,
            "hip_angle": hip,
            "spine_angle": spine,
            "shoulder_hip_vertical_ratio": torso,
            "stance_width_ratio": stance,
        }

    def test_counts_squat_when_final_stand_differs_from_initial_stand(self):
        counter = self._counter()
        updates = [
            *[("stand", self._metrics(160, 150, 160)) for _ in range(5)],
            *[("down", self._metrics(130, 135, 150)) for _ in range(5)],
            *[("bottom", self._metrics(95, 100, 145)) for _ in range(4)],
            *[("up", self._metrics(130, 135, 150)) for _ in range(6)],
            *[("stand", self._metrics(166, 156, 166)) for _ in range(3)],
        ]

        last_result = None
        for phase, metrics in updates:
            last_result = counter.update(phase, True, metrics)

        self.assertEqual((True, True), last_result)
        self.assertEqual(1, counter.get_count())
        self.assertEqual(1, counter.get_correct_count())

    def test_waits_in_final_stand_until_min_rep_frames(self):
        counter = self._counter()
        updates = [
            *[("stand", self._metrics(160, 150, 160)) for _ in range(5)],
            *[("down", self._metrics(130, 135, 150)) for _ in range(3)],
            *[("bottom", self._metrics(95, 100, 145)) for _ in range(3)],
            *[("up", self._metrics(130, 135, 150)) for _ in range(8)],
            *[("stand", self._metrics(166, 156, 166)) for _ in range(4)],
        ]

        completed = []
        for phase, metrics in updates:
            completed.append(counter.update(phase, True, metrics)[0])

        self.assertFalse(completed[-2])
        self.assertTrue(completed[-1])
        self.assertEqual(1, counter.get_count())

    def test_does_not_count_without_valid_initial_stand(self):
        counter = self._counter()
        updates = [
            *[("down", self._metrics(130, 135, 150)) for _ in range(4)],
            *[("bottom", self._metrics(95, 100, 145)) for _ in range(3)],
            *[("up", self._metrics(130, 135, 150)) for _ in range(4)],
            ("stand", self._metrics(160, 150, 160)),
        ]

        for phase, metrics in updates:
            counter.update(phase, True, metrics)

        self.assertEqual(0, counter.get_count())

    def test_does_not_arm_until_stand_is_stable_for_enough_frames(self):
        counter = self._counter()
        updates = [
            *[("stand", self._metrics(160, 150, 160)) for _ in range(4)],
            *[("down", self._metrics(130, 135, 150)) for _ in range(5)],
            *[("bottom", self._metrics(95, 100, 145)) for _ in range(4)],
            *[("up", self._metrics(130, 135, 150)) for _ in range(6)],
            *[("stand", self._metrics(166, 156, 166)) for _ in range(3)],
        ]

        for phase, metrics in updates:
            counter.update(phase, True, metrics)

        self.assertEqual(0, counter.get_count())


if __name__ == "__main__":
    unittest.main()
