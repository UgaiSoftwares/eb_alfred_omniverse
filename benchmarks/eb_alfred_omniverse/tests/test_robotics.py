import unittest

from ..robotics.workcell import CASES, blocked_destination, contact_body


class RobotWorkcellTests(unittest.TestCase):
    def test_only_obstructed_case_lacks_goal_clearance(self):
        for name, case in CASES.items():
            with self.subTest(case=name):
                self.assertEqual(blocked_destination(case.goal_xy), case.expected_failure == "blocked_destination")

    def test_contact_mesh_is_attributed_to_the_correct_body(self):
        self.assertEqual(
            contact_body("/World/Franka/panda_leftfinger/geometry/mesh"),
            "/World/Franka/panda_leftfinger",
        )
        self.assertEqual(contact_body("/World/Obstacle/CollisionShape"), "/World/Obstacle")
