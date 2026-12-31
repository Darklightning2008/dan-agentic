import io
import wave
import unittest
from unittest.mock import Mock, patch

import numpy as np

from dan_voice import SR, Voice
from operations.dan_groq_speech import transcribe_command


class GroqVoiceTests(unittest.TestCase):
    def test_request_is_english_large_v3_with_pcm_wav(self):
        response = io.BytesIO(b'{"text":"Any quote emails?"}')
        pcm = b"\x01\x00" * 1600
        with patch("operations.dan_groq_speech.urlopen", return_value=response) as opening:
            self.assertEqual(transcribe_command(pcm, SR, "fixture-key"), "Any quote emails?")
        request = opening.call_args.args[0]
        self.assertEqual(request.get_method(), "POST")
        self.assertIn(b'name="model"\r\n\r\nwhisper-large-v3', request.data)
        self.assertIn(b'name="language"\r\n\r\nen', request.data)
        self.assertIn(b'name="temperature"\r\n\r\n0', request.data)
        with wave.open(io.BytesIO(request.data[request.data.index(b"RIFF"):]), "rb") as wav:
            self.assertEqual(wav.getframerate(), SR)
            self.assertEqual(wav.readframes(1600), pcm)

    def test_groq_commands_and_rate_limit_fallback(self):
        voice = Mock()
        raw = np.arange(1600, dtype=np.int16).tobytes()
        with patch.dict("os.environ", {"GROQ_API_KEY": "fixture-key"}), \
                patch("dan_voice.load_conf", return_value={}), \
                patch.object(Voice, "whisper_text", return_value="Cancel quote") as local, \
                patch("operations.dan_groq_speech.transcribe_command",
                      side_effect=["Any quote emails?", RuntimeError("Groq returned HTTP 429.")]):
            Voice._recognize(voice, raw, None, 30, False)
            voice._deliver.assert_called_once_with("Any quote emails?", False)
            local.assert_not_called()
            Voice._recognize(voice, raw, None, 30, False)
            voice._deliver.assert_called_with("Cancel quote", False)
            local.assert_called_once()

    def test_silence_never_reaches_a_recognizer(self):
        voice = Mock()
        with patch("operations.dan_groq_speech.transcribe_command") as cloud, \
                patch.object(Voice, "whisper_text") as local:
            Voice._recognize(voice, bytes(32000), None, 0, False)
        voice.silence.emit.assert_called_once()
        voice._deliver.assert_not_called()
        cloud.assert_not_called()
        local.assert_not_called()

    def test_capture_keeps_words_after_a_short_pause(self):
        voice = Mock(BLOCK=1280, suppress_until=0, floor_db=-70, _lowmic_warned=True)
        levels = [1000] * 5 + [0] * 12 + [2000] * 5 + [0] * 16
        stream = Mock()
        stream.read.side_effect = [(np.full((1280, 1), level, dtype=np.int16), False)
                                   for level in levels]
        voice._is_speech.side_effect = [level > 0 for level in levels]
        with patch("dan_voice.threading.Thread") as worker, patch("dan_voice.load_conf", return_value={}):
            Voice._record(voice, stream, False)
        samples = np.frombuffer(worker.call_args.kwargs["args"][0], dtype=np.int16)
        self.assertIn(1000, samples)
        self.assertIn(2000, samples)
        voice.silence.emit.assert_not_called()
