import os
import sys
import types
import unittest
from unittest.mock import Mock, patch

import dan_voice


def openwakeword_stub(model_factory):
    package = types.ModuleType("openwakeword")
    package.__path__ = []
    model_module = types.ModuleType("openwakeword.model")
    model_module.Model = model_factory
    return patch.dict(sys.modules, {
        "openwakeword": package,
        "openwakeword.model": model_module,
    })


class WakeWordTests(unittest.TestCase):
    def setUp(self):
        self.voice = dan_voice.Voice()
        self.statuses = []
        self.voice.status.connect(self.statuses.append)

    def test_loads_local_hey_dan_onnx_model(self):
        loaded_model = object()
        model_factory = Mock(return_value=loaded_model)

        with openwakeword_stub(model_factory):
            self.voice._load_oww()

        model_factory.assert_called_once_with(
            wakeword_models=[os.path.join(dan_voice.HERE, "hey_DAN.onnx")],
            inference_framework="onnx",
        )
        self.assertIs(self.voice.oww, loaded_model)
        self.assertIn("Hey DAN wake-word detection is ready.", self.statuses)

    def test_load_failure_reports_error_and_keeps_push_to_talk_available(self):
        model_factory = Mock(side_effect=RuntimeError("invalid test model"))

        with openwakeword_stub(model_factory), patch.object(dan_voice, "sd", object()):
            self.voice._load_oww()
            self.voice.trigger()

        self.assertIsNone(self.voice.oww)
        self.assertTrue(any("invalid test model" in status for status in self.statuses))
        self.assertTrue(any("Push-to-talk remains available" in status for status in self.statuses))
        self.assertTrue(self.voice._trigger.is_set())


if __name__ == "__main__":
    unittest.main()
