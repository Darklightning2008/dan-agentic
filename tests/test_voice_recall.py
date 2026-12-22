import tempfile
import unittest
from unittest.mock import Mock, patch
from dan_agent_memory import workflow_phrase
from dan_ui import Dog, QMessageBox


class VoiceRecallTests(unittest.TestCase):
    def test_exact_persistent_recall(self):
        with tempfile.TemporaryDirectory() as home:
            workflow_phrase(home, "Review   my ORDERS", "order-plan")
            self.assertEqual(workflow_phrase(home, "review my orders."), "order-plan")
            self.assertIsNone(workflow_phrase(home, "delete my orders"))

    def test_quit_is_confirmed_even_when_busy(self):
        for answer in (QMessageBox.Cancel, QMessageBox.Yes):
            dog = Mock(quit_prompt_open=False)
            with patch("dan_ui.QApplication") as app, patch.object(QMessageBox, "question", return_value=answer):
                Dog._confirm_quit(dog)
                self.assertEqual(app.quit.called, answer == QMessageBox.Yes)
                self.assertEqual(dog.workflow_runner.stop.called, answer == QMessageBox.Yes)
