"""Loopback-only receiver for locally transcribed WhatsApp Web call audio."""

import hmac
import json
import os
import re
import secrets
import tempfile
import threading
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from jarvis_core import QObject, Signal, load_conf, update_conf


MAX_AUDIO_BYTES = 25 * 1024 * 1024
EXTENSION_ORIGIN = re.compile(r"^chrome-extension://[a-p]{32}$")
STOP_WORDS = {
    "about", "after", "again", "also", "and", "are", "because", "been", "before", "being", "but",
    "can", "could", "did", "does", "for", "from", "get", "got", "had", "has", "have", "her",
    "here", "him", "his", "how", "into", "its", "just", "like", "make", "more", "most", "much",
    "not", "our", "out", "over", "said", "she", "should", "some", "than", "that", "the", "their",
    "them", "then", "there", "these", "they", "this", "those", "through", "time", "too", "very",
    "was", "were", "what", "when", "where", "which", "who", "will", "with", "would", "your",
}


def summarize_transcript(transcript, max_sentences=4):
    """Return a short extractive summary without sending text to an online service."""
    sentences = [sentence.strip() for sentence in re.split(r"(?<=[.!?])\s+", transcript) if sentence.strip()]
    if not sentences:
        return ""
    if len(sentences) <= max_sentences:
        return " ".join(sentences)

    words = [word.lower() for word in re.findall(r"\b[\w'-]+\b", transcript)]
    frequencies = Counter(word for word in words if word not in STOP_WORDS and len(word) > 2)
    if not frequencies:
        return " ".join(sentences[:max_sentences])

    scored = []
    for index, sentence in enumerate(sentences):
        terms = [word.lower() for word in re.findall(r"\b[\w'-]+\b", sentence)]
        score = sum(frequencies[word] for word in terms if word not in STOP_WORDS and len(word) > 2)
        scored.append((score / max(1, len(terms)) ** 0.5, index, sentence))
    selected = sorted(scored, reverse=True)[:max_sentences]
    return " ".join(sentence for _, _, sentence in sorted(selected, key=lambda item: item[1]))


def _transcribe_local(audio_path):
    from jarvis_voice import Voice

    if Voice.whisper is None:
        if Voice.whisper_loading:
            deadline = time.monotonic() + 180
            while Voice.whisper_loading and time.monotonic() < deadline:
                time.sleep(0.2)
        else:
            Voice._load_whisper_model()
    if Voice.whisper_loading:
        raise RuntimeError("The offline speech model is still loading. Try the summary again later.")
    model = Voice.whisper
    if not model:
        raise RuntimeError("The offline Whisper model is unavailable. Install faster-whisper from Jarvis's approved package list.")

    language = load_conf().get("whisper_lang", "en")
    language = None if language in ("", "auto", None) else language
    segments, _ = model.transcribe(
        audio_path,
        language=language,
        beam_size=1,
        vad_filter=True,
        condition_on_previous_text=False,
        without_timestamps=True,
    )
    transcript = " ".join(segment.text.strip() for segment in segments).strip()
    if not transcript:
        raise RuntimeError("No clear speech was detected in the call audio.")
    return transcript


class CallSummarySignals(QObject):
    summary_ready = Signal(str)
    failed = Signal(str)


class CallAudioServer:
    """Accept audio only from the paired extension and transcribe it offline."""

    def __init__(self, signals):
        self.signals = signals
        self.server = None
        self.thread = None
        self._lock = threading.Lock()
        self.token = self._get_pairing_token()

    @staticmethod
    def _get_pairing_token():
        token = load_conf().get("whatsapp_call_token")
        if isinstance(token, str) and len(token) >= 40:
            return token
        token = secrets.token_urlsafe(32)
        update_conf(whatsapp_call_token=token)
        if load_conf().get("whatsapp_call_token") != token:
            raise OSError("Jarvis couldn't save the WhatsApp extension pairing token.")
        return token

    @property
    def address(self):
        if self.server is None:
            return None
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    @property
    def port(self):
        if self.server is None:
            return None
        return self.server.server_address[1]

    def start(self):
        with self._lock:
            if self.server is not None:
                return self.port
            owner = self
            configured_port = load_conf().get("whatsapp_call_port", 0)
            try:
                configured_port = int(configured_port)
            except (TypeError, ValueError):
                configured_port = 0
            if configured_port < 0 or configured_port > 65535:
                configured_port = 0

            class Handler(BaseHTTPRequestHandler):
                server_version = "JarvisCallBridge"

                def log_message(self, _format, *_args):
                    return

                def _origin(self):
                    origin = self.headers.get("Origin", "")
                    return origin if EXTENSION_ORIGIN.fullmatch(origin) else None

                def _respond(self, status, data, origin=None):
                    body = json.dumps(data).encode("utf-8")
                    self.send_response(status)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    if origin:
                        self.send_header("Access-Control-Allow-Origin", origin)
                        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Jarvis-Token")
                        self.send_header("Vary", "Origin")
                    self.end_headers()
                    self.wfile.write(body)

                def do_GET(self):
                    origin = self._origin()
                    if not origin or self.path != "/health":
                        return self._respond(403, {"error": "Extension origin is not allowed."})
                    if not hmac.compare_digest(self.headers.get("X-Jarvis-Token", ""), owner.token):
                        return self._respond(401, {"error": "Pairing token is invalid."}, origin)
                    self._respond(200, {"status": "ready"}, origin)

                def do_OPTIONS(self):
                    origin = self._origin()
                    if not origin or self.path not in ("/audio", "/health"):
                        return self._respond(403, {"error": "Extension origin is not allowed."})
                    self._respond(200, {}, origin)

                def do_POST(self):
                    origin = self._origin()
                    if not origin or self.path != "/audio":
                        return self._respond(403, {"error": "Extension origin is not allowed."})
                    if not hmac.compare_digest(self.headers.get("X-Jarvis-Token", ""), owner.token):
                        return self._respond(401, {"error": "Pairing token is invalid."}, origin)
                    if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "audio/webm":
                        return self._respond(415, {"error": "Expected a WebM audio recording."}, origin)
                    try:
                        length = int(self.headers.get("Content-Length", ""))
                    except ValueError:
                        return self._respond(400, {"error": "A valid content length is required."}, origin)
                    if length <= 0 or length > MAX_AUDIO_BYTES:
                        return self._respond(413, {"error": "Call recording is empty or exceeds 25 MiB."}, origin)

                    audio = self.rfile.read(length)
                    if len(audio) != length:
                        return self._respond(400, {"error": "The audio upload was incomplete."}, origin)
                    try:
                        temporary = tempfile.NamedTemporaryFile(suffix=".webm", delete=False)
                        with temporary:
                            temporary.write(audio)
                    except OSError as error:
                        return self._respond(500, {"error": f"Couldn't store the recording locally: {error}"}, origin)
                    self._respond(202, {"status": "accepted"}, origin)
                    threading.Thread(
                        target=owner._transcribe_and_delete,
                        args=(temporary.name,),
                        name="jarvis-call-summary",
                        daemon=True,
                    ).start()

            server = ThreadingHTTPServer(("127.0.0.1", configured_port), Handler)
            server.daemon_threads = True
            if configured_port == 0:
                update_conf(whatsapp_call_port=server.server_address[1])
                if load_conf().get("whatsapp_call_port") != server.server_address[1]:
                    server.server_close()
                    raise OSError("Jarvis couldn't save the local call bridge port.")
            self.server = server
            self.thread = threading.Thread(target=server.serve_forever,
                                           name="jarvis-call-bridge", daemon=True)
            self.thread.start()
            return self.port

    def stop(self):
        with self._lock:
            server, self.server = self.server, None
            thread, self.thread = self.thread, None
        if server is not None:
            server.shutdown()
            server.server_close()
        if thread is not None:
            thread.join(timeout=2)

    def _transcribe_and_delete(self, audio_path):
        try:
            transcript = _transcribe_local(audio_path)
            summary = summarize_transcript(transcript)
            self.signals.summary_ready.emit(summary)
        except (OSError, RuntimeError, ValueError) as error:
            self.signals.failed.emit(str(error))
        finally:
            try:
                os.remove(audio_path)
            except FileNotFoundError:
                pass
            except OSError as error:
                self.signals.failed.emit(f"Couldn't delete the temporary call recording: {error}")
