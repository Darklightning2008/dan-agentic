import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from dan_csv_arrivals import CsvArrivals
from dan_ui import Dog
from dan_voice import Voice


class VoiceOperationsTests(unittest.TestCase):
    def test_new_csv_must_settle_and_is_offered_once(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "old.csv").touch()
            watch = CsvArrivals(root)
            path = root / "new.CSV"
            path.write_text("amount")
            self.assertEqual(watch.poll(), [])
            path.write_text("amount\n15")
            self.assertEqual(watch.poll(), [])
            self.assertEqual(watch.poll(), [str(path)])
            self.assertEqual(watch.poll(), [])

    def test_warming_model_falls_back_promptly(self):
        with patch.object(Voice, "whisper_loading", True), patch("dan_voice.time.monotonic", side_effect=[10, 10.4]):
            with self.assertRaisesRegex(RuntimeError, "still loading"):
                Voice._whisper_model()

    def test_heard_event_and_dispatch_share_id(self):
        dog = Mock()
        dog._handle_voice_quote.return_value = False
        Dog.on_heard(dog, "check inventory")
        token = dog._command_event.call_args.kwargs["request_id"]
        dog.submit.assert_called_once_with("check inventory", quote=True, request_id=token)


    def test_only_latest_speech_completion_can_start_followup(self):
        dog = Mock(_speech_turn=2, _speech_interrupted=False)
        Dog._on_speech_finished(dog, 1, True)
        dog.voice.continue_once.assert_not_called()
        with patch("dan_ui.QApplication.activeModalWidget", return_value=None):
            Dog._on_speech_finished(dog, 2, False)
            dog.voice.continue_once.assert_not_called()
            Dog._on_speech_finished(dog, 2, True)
        dog.voice.continue_once.assert_called_once()
        self.assertTrue(dog._voice_followup)

    def test_speech_delivers_complete_reply_before_followup(self):
        from dan_voice import speak

        text = "This complete quote reply must be played before requesting approval. " * 8
        finished = Mock()
        with patch("dan_voice.MUTED", {"v": False}), patch("dan_voice.edge_tts", None), \
                patch("dan_voice._speak_local") as playback:
            playback.side_effect = lambda _text, _cancelled: finished.assert_not_called()
            with patch("dan_voice.threading.Thread") as worker:
                speak(text, finished=finished)
                worker.call_args.kwargs["target"]()
            self.assertEqual(playback.call_args.args[0], text)
            finished.assert_called_once()


    def test_copilot_interrupt_waits_for_playback_before_opening_mic(self):
        from threading import Event

        cancel = Event()
        dog = Mock(_speech_turn=1, _speech_cancel=cancel, _speech_interrupted=False)
        Dog.start_voice(dog)
        self.assertTrue(cancel.is_set())
        dog.voice.trigger.assert_not_called()
        Dog._on_speech_finished(dog, 1, True)
        dog.start_voice.assert_called_once()
        dog.voice.continue_once.assert_not_called()

    def test_business_tools_accept_spoken_shortcuts(self):
        dog = Mock(chat=None, chat_log=[])
        Dog.submit(dog, "Dan, open operations brief.")
        dog._review_operations_brief.assert_called_once()
        Dog.submit(dog, "Show me my business forecast.")
        dog._review_business_insights.assert_called_once_with("forecast")
        Dog.submit(dog, "Open customer handoffs")
        dog._review_customer_handoffs.assert_called_once()
