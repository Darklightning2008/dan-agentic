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
        Dog.on_heard(dog, "check inventory")
        token = dog._command_event.call_args.kwargs["request_id"]
        dog.submit.assert_called_once_with("check inventory", quote=True, request_id=token)
