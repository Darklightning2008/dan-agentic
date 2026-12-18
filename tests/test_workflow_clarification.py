import unittest

from dan_core import Brain


class WorkflowClarificationTests(unittest.TestCase):
    def test_study_timer_with_wait_and_notification_needs_no_outcome_clarification(self):
        request = ("Create a workflow named Study timer. When I start it manually, wait 2 seconds, "
                   "then show a notification saying Study session finished.")
        self.assertEqual(Brain._workflow_missing_details(request), [])


if __name__ == "__main__":
    unittest.main()
