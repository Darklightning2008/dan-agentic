"""Private phone voice page and Android screen-mirroring helpers."""

import glob
import hmac
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


MAX_AUDIO_BYTES = 25 * 1024 * 1024
MAX_MESSAGE_CHARS = 3000

PHONE_PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<title>JARVIS phone</title>
<style>
body{font:16px system-ui,sans-serif;max-width:620px;margin:24px auto;padding:0 16px;background:#101827;color:#e8edf5}
main{background:#1b2638;border-radius:16px;padding:20px}
button,input{font:inherit;border:0;border-radius:8px;padding:11px;margin:4px}
button{background:#73e5b3;color:#082f24;font-weight:650}
button.secondary{background:#36445a;color:#e8edf5}
button:disabled{opacity:.5}
input{box-sizing:border-box;width:100%;background:#101827;color:#e8edf5}
#status{min-height:28px;color:#9eb0ca}
#conversation{white-space:pre-wrap;overflow-wrap:anywhere;max-height:45vh;overflow:auto}
.entry{padding:9px;margin:8px 0;border-radius:8px;background:#26344a}
.you{border-left:3px solid #73e5b3}.jarvis{border-left:3px solid #78b9ff}
#talk{display:none}#recording{color:#ffb4a2}
</style>
</head>
<body>
<main>
<h1>JARVIS · Private phone voice</h1>
<p>Voice is sent to your PC for local transcription. You can ask JARVIS to use its existing desktop features; approval dialogs still appear on the PC. This is not a carrier phone call.</p>
<label for="pairing">Pairing token (only needed if it wasn't included in the link)</label>
<input id="pairing" autocomplete="off" placeholder="Paste pairing token">
<button id="connect">Connect</button>
<p id="status">Connect with your private pairing token.</p>
<div id="incoming" hidden>
  <strong>JARVIS is calling</strong>
  <button id="accept">Answer</button><button id="decline" class="secondary">Decline</button>
</div>
<div id="talk">
  <button id="start">Start conversation</button><button id="end" class="secondary">End</button>
  <p id="recording"></p>
  <button id="record">Record a message</button><button id="sendAudio" class="secondary" disabled>Stop & send</button>
  <form id="textForm"><input id="text" placeholder="Or type a message"><button>Send</button></form>
  <div id="conversation" aria-live="polite"></div>
</div>
</main>
<script>
const pairing = document.getElementById("pairing");
const statusText = document.getElementById("status");
const incoming = document.getElementById("incoming");
const talk = document.getElementById("talk");
const recorderLabel = document.getElementById("recording");
const conversation = document.getElementById("conversation");
let token = sessionStorage.getItem("jarvisPhoneToken") || "";
let state = "idle";
let mediaRecorder = null;
let mediaStream = null;
let audioChunks = [];
let ringAudio = null;

if (!token && location.hash.length > 1) {
    token = decodeURIComponent(location.hash.slice(1));
    sessionStorage.setItem("jarvisPhoneToken", token);
}
if (location.hash) history.replaceState(null, "", location.pathname);
pairing.value = token;

async function request(path, options = {}) {
    const headers = {...(options.headers || {}), "X-Jarvis-Token": token};
    const response = await fetch(path, {...options, headers});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Request failed.");
    return data;
}

function showEntry(role, text) {
    const entry = document.createElement("div");
    entry.className = "entry " + role;
    entry.textContent = (role === "you" ? "You: " : "JARVIS: ") + text;
    conversation.appendChild(entry);
    conversation.scrollTop = conversation.scrollHeight;
}

function speak(text) {
    if (!("speechSynthesis" in window)) return;
    speechSynthesis.cancel();
    speechSynthesis.speak(new SpeechSynthesisUtterance(text));
}

function unlockRingAudio() {
    const AudioContextClass = window.AudioContext || window.webkitAudioContext;
    if (!ringAudio && AudioContextClass) ringAudio = new AudioContextClass();
    if (ringAudio && ringAudio.state === "suspended") {
        ringAudio.resume().catch(() => { statusText.textContent = "Phone call alerts are muted by the browser."; });
    }
}

function playRing() {
    if (!ringAudio || ringAudio.state !== "running") return;
    [660, 880].forEach((frequency, index) => {
        const start = ringAudio.currentTime + index * 0.28;
        const oscillator = ringAudio.createOscillator();
        const volume = ringAudio.createGain();
        oscillator.frequency.value = frequency;
        volume.gain.setValueAtTime(0.0001, start);
        volume.gain.exponentialRampToValueAtTime(0.12, start + 0.02);
        volume.gain.exponentialRampToValueAtTime(0.0001, start + 0.2);
        oscillator.connect(volume);
        volume.connect(ringAudio.destination);
        oscillator.start(start);
        oscillator.stop(start + 0.22);
    });
}

async function connect() {
    token = pairing.value.trim();
    if (!token) throw new Error("Enter the pairing token from JARVIS.");
    sessionStorage.setItem("jarvisPhoneToken", token);
    await request("/api/status");
    statusText.textContent = "Connected. Start a conversation or wait for JARVIS to call.";
    talk.style.display = "block";
    await refreshState();
}

async function refreshState() {
    if (!token) return;
    try {
        const result = await request("/api/status");
        const wasRinging = state === "ringing";
        state = result.state;
        incoming.hidden = state !== "ringing";
        if (state === "ringing" && !wasRinging) {
            if (navigator.vibrate) navigator.vibrate([250, 150, 250]);
            playRing();
        }
        if (state === "active") {
            statusText.textContent = "Conversation active. Record a message or type below.";
            talk.style.display = "block";
        } else if (state === "idle") {
            statusText.textContent = "Connected. Start a conversation or wait for JARVIS to call.";
        }
    } catch (error) {
        statusText.textContent = error.message;
    }
}

async function sendText(text) {
    const value = text.trim();
    if (!value) return;
    showEntry("you", value);
    const result = await request("/api/chat", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({text: value})
    });
    showEntry("jarvis", result.reply);
    speak(result.reply);
}

document.getElementById("connect").addEventListener("click", () => {
    unlockRingAudio();
    connect().catch(error => { statusText.textContent = error.message; });
});
document.getElementById("start").addEventListener("click", async () => {
    try {
        unlockRingAudio();
        const result = await request("/api/call", {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({action: "start"})
        });
        state = result.state;
        await refreshState();
    } catch (error) { statusText.textContent = error.message; }
});
document.getElementById("accept").addEventListener("click", async () => {
    try {
        await request("/api/call", {method: "POST", headers: {"Content-Type": "application/json"},
                                    body: JSON.stringify({action: "accept"})});
        await refreshState();
    } catch (error) { statusText.textContent = error.message; }
});
document.getElementById("decline").addEventListener("click", async () => {
    try {
        await request("/api/call", {method: "POST", headers: {"Content-Type": "application/json"},
                                    body: JSON.stringify({action: "decline"})});
        await refreshState();
    } catch (error) { statusText.textContent = error.message; }
});
document.getElementById("end").addEventListener("click", async () => {
    try {
        await request("/api/call", {method: "POST", headers: {"Content-Type": "application/json"},
                                    body: JSON.stringify({action: "end"})});
        await refreshState();
    } catch (error) { statusText.textContent = error.message; }
});
document.getElementById("record").addEventListener("click", async () => {
    try {
        if (!navigator.mediaDevices || !window.MediaRecorder) throw new Error("This browser doesn't support microphone recording.");
        mediaStream = await navigator.mediaDevices.getUserMedia({audio: true});
        audioChunks = [];
        mediaRecorder = new MediaRecorder(mediaStream);
        mediaRecorder.addEventListener("dataavailable", event => {
            if (event.data.size) audioChunks.push(event.data);
        });
        mediaRecorder.addEventListener("stop", async () => {
            recorderLabel.textContent = "Transcribing locally…";
            try {
                const blob = new Blob(audioChunks, {type: mediaRecorder.mimeType || "audio/webm"});
                const result = await request("/api/voice", {
                    method: "POST", headers: {"Content-Type": "audio/webm"}, body: blob
                });
                showEntry("you", result.transcript);
                showEntry("jarvis", result.reply);
                speak(result.reply);
            } catch (error) { statusText.textContent = error.message; }
            finally {
                recorderLabel.textContent = "";
                if (mediaStream) mediaStream.getTracks().forEach(track => track.stop());
                mediaStream = null;
                document.getElementById("sendAudio").disabled = true;
            }
        });
        mediaRecorder.start();
        recorderLabel.textContent = "Recording…";
        document.getElementById("sendAudio").disabled = false;
    } catch (error) { statusText.textContent = error.message; }
});
document.getElementById("sendAudio").addEventListener("click", () => {
    if (mediaRecorder && mediaRecorder.state !== "inactive") mediaRecorder.stop();
});
document.getElementById("textForm").addEventListener("submit", event => {
    event.preventDefault();
    const input = document.getElementById("text");
    const value = input.value;
    input.value = "";
    sendText(value).catch(error => { statusText.textContent = error.message; });
});
setInterval(refreshState, 2000);
if (token) connect().catch(error => { statusText.textContent = error.message; });
</script>
</body>
</html>"""


def _winget_executable(package, executable):
    local_app_data = os.environ.get("LOCALAPPDATA")
    if not local_app_data:
        return None
    pattern = os.path.join(
        local_app_data, "Microsoft", "WinGet", "Packages", package + "_*", "**", executable)
    return next((path for path in glob.glob(pattern, recursive=True) if os.path.isfile(path)), None)


def find_adb():
    executable = shutil.which("adb") or shutil.which("adb.exe")
    if executable:
        return executable
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    sdk_adb = os.path.join(local_app_data, "Android", "Sdk", "platform-tools", "adb.exe")
    return sdk_adb if os.path.isfile(sdk_adb) else _winget_executable("Google.PlatformTools", "adb.exe")


def find_scrcpy():
    return (shutil.which("scrcpy") or shutil.which("scrcpy.exe")
            or _winget_executable("Genymobile.scrcpy", "scrcpy.exe"))


def find_tailscale():
    executable = shutil.which("tailscale") or shutil.which("tailscale.exe")
    if executable:
        return executable
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    tailscale = os.path.join(program_files, "Tailscale", "tailscale.exe")
    return tailscale if os.path.isfile(tailscale) else None


def list_android_devices(adb=None):
    executable = adb or find_adb()
    if not executable:
        raise FileNotFoundError("Android Platform Tools (adb) were not found on PATH.")
    result = subprocess.run(
        [executable, "devices", "-l"],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError("ADB could not list Android devices: " + (detail[:250] or "unknown error"))

    devices = []
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) < 2 or fields[0] == "List":
            continue
        attributes = dict(
            item.split(":", 1) for item in fields[2:] if ":" in item
        )
        devices.append({
            "serial": fields[0],
            "state": fields[1],
            "model": attributes.get("model", "").replace("_", " "),
        })
    return devices


def launch_android_mirror(serial, adb=None, scrcpy=None):
    if not isinstance(serial, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", serial):
        raise ValueError("Choose a valid Android device first.")
    adb_path = adb or find_adb()
    scrcpy_path = scrcpy or find_scrcpy()
    if not adb_path:
        raise FileNotFoundError("Android Platform Tools (adb) were not found on PATH.")
    if not scrcpy_path:
        raise FileNotFoundError("scrcpy was not found on PATH.")
    devices = list_android_devices(adb_path)
    if not any(device["serial"] == serial and device["state"] == "device" for device in devices):
        raise RuntimeError("That Android device is not connected and authorized for USB debugging.")
    environment = os.environ.copy()
    environment["PATH"] = os.path.dirname(adb_path) + os.pathsep + environment.get("PATH", "")
    return subprocess.Popen(
        [scrcpy_path, "--serial", serial],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        env=environment,
    )


class PhoneCallServer:
    """Localhost-only voice-chat service intended for access through Tailscale Serve."""

    def __init__(self, message_handler=None):
        self.server = None
        self.thread = None
        self._lock = threading.RLock()
        self._chat_lock = threading.Lock()
        self._voice_lock = threading.Lock()
        self._state = "idle"
        self._last_seen = 0.0
        self._history = []
        self.message_handler = message_handler
        self.token = self._get_pairing_token()

    @staticmethod
    def _get_pairing_token():
        from jarvis_core import load_conf, update_conf

        token = load_conf().get("phone_call_token")
        if isinstance(token, str) and len(token) >= 40:
            return token
        token = secrets.token_urlsafe(32)
        update_conf(phone_call_token=token)
        if load_conf().get("phone_call_token") != token:
            raise OSError("JARVIS couldn't save the phone-call pairing token.")
        return token

    @property
    def port(self):
        return self.server.server_address[1] if self.server is not None else None

    def start(self):
        from jarvis_core import load_conf, update_conf

        with self._lock:
            if self.server is not None:
                return self.port
            configured_port = load_conf().get("phone_call_port", 0)
            try:
                configured_port = int(configured_port)
            except (TypeError, ValueError):
                configured_port = 0
            if not 0 <= configured_port <= 65535:
                configured_port = 0

            owner = self

            class Handler(BaseHTTPRequestHandler):
                server_version = "JarvisPhone"

                def log_message(self, _format, *_args):
                    return

                def _send(self, status, value, content_type="application/json; charset=utf-8"):
                    body = value if isinstance(value, bytes) else json.dumps(value).encode("utf-8")
                    self.send_response(status)
                    self.send_header("Content-Type", content_type)
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.send_header("Referrer-Policy", "no-referrer")
                    self.send_header("Permissions-Policy", "microphone=(self), camera=()")
                    if content_type.startswith("text/html"):
                        self.send_header(
                            "Content-Security-Policy",
                            "default-src 'self'; connect-src 'self'; media-src 'self' blob:; "
                            "img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                            "script-src 'self' 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'",
                        )
                    self.end_headers()
                    self.wfile.write(body)

                def _authorized(self):
                    return hmac.compare_digest(self.headers.get("X-Jarvis-Token", ""), owner.token)

                def _read_body(self, limit):
                    try:
                        length = int(self.headers.get("Content-Length", ""))
                    except ValueError:
                        return None, (400, {"error": "A valid content length is required."})
                    if length <= 0 or length > limit:
                        return None, (413, {"error": "Request body is empty or too large."})
                    body = self.rfile.read(length)
                    if len(body) != length:
                        return None, (400, {"error": "The request body was incomplete."})
                    return body, None

                def do_GET(self):
                    if self.path == "/":
                        return self._send(200, PHONE_PAGE.encode("utf-8"), "text/html; charset=utf-8")
                    if self.path == "/api/status":
                        if not self._authorized():
                            return self._send(401, {"error": "Pairing token is missing or invalid."})
                        state = owner.current_state()
                        return self._send(200, {"state": state})
                    return self._send(404, {"error": "Not found."})

                def do_POST(self):
                    if not self._authorized():
                        return self._send(401, {"error": "Pairing token is missing or invalid."})
                    if self.path == "/api/call":
                        body, error = self._read_body(1024)
                        if error:
                            return self._send(*error)
                        try:
                            request = json.loads(body.decode("utf-8"))
                        except (UnicodeDecodeError, json.JSONDecodeError):
                            return self._send(400, {"error": "Expected a JSON call action."})
                        if not isinstance(request, dict):
                            return self._send(400, {"error": "Expected a JSON call action."})
                        try:
                            state = owner.set_call_state(request.get("action"))
                        except ValueError as call_error:
                            return self._send(409, {"error": str(call_error)})
                        return self._send(200, {"state": state})
                    if self.path == "/api/chat":
                        body, error = self._read_body(16 * 1024)
                        if error:
                            return self._send(*error)
                        try:
                            request = json.loads(body.decode("utf-8"))
                        except (UnicodeDecodeError, json.JSONDecodeError):
                            return self._send(400, {"error": "Expected a JSON message."})
                        text = request.get("text") if isinstance(request, dict) else None
                        if not isinstance(text, str) or not text.strip() or len(text) > MAX_MESSAGE_CHARS:
                            return self._send(400, {"error": f"Message must be 1-{MAX_MESSAGE_CHARS} characters."})
                        try:
                            answer = owner.respond(text.strip())
                        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as assistant_error:
                            return self._send(502, {"error": str(assistant_error)[:300]})
                        return self._send(200, {"reply": answer})
                    if self.path == "/api/voice":
                        if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "audio/webm":
                            return self._send(415, {"error": "Expected a WebM audio recording."})
                        body, error = self._read_body(MAX_AUDIO_BYTES)
                        if error:
                            return self._send(*error)
                        if not owner._voice_lock.acquire(blocking=False):
                            return self._send(429, {"error": "A voice message is already being processed."})
                        try:
                            with owner._lock:
                                if owner._state != "active":
                                    return self._send(409, {"error": "Start or answer a call first."})
                            transcript = owner.transcribe(body)
                            if len(transcript) > MAX_MESSAGE_CHARS:
                                return self._send(
                                    413, {"error": f"Transcribed message exceeds {MAX_MESSAGE_CHARS} characters."})
                            answer = owner.respond(transcript)
                        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as voice_error:
                            return self._send(422, {"error": str(voice_error)[:300]})
                        finally:
                            owner._voice_lock.release()
                        return self._send(200, {"transcript": transcript, "reply": answer})
                    return self._send(404, {"error": "Not found."})

            server = ThreadingHTTPServer(("127.0.0.1", configured_port), Handler)
            server.daemon_threads = True
            if configured_port == 0:
                try:
                    update_conf(phone_call_port=server.server_address[1])
                    if load_conf().get("phone_call_port") != server.server_address[1]:
                        raise OSError("JARVIS couldn't save its local phone-call port.")
                except (OSError, RuntimeError, ValueError):
                    server.server_close()
                    raise
            self.server = server
            self.thread = threading.Thread(target=server.serve_forever, name="jarvis-phone-call", daemon=True)
            self.thread.start()
            return self.port

    def stop(self):
        with self._lock:
            server, self.server = self.server, None
            thread, self.thread = self.thread, None
            self._state = "idle"
        if server is not None:
            server.shutdown()
            server.server_close()
        if thread is not None:
            thread.join(timeout=2)

    def ring(self):
        with self._lock:
            if self._state in ("ringing", "active") and time.monotonic() - self._last_seen > 60:
                self._state = "idle"
            if self.server is None or self._state != "idle":
                return False
            self._state = "ringing"
            self._last_seen = time.monotonic()
            with self._chat_lock:
                self._history = []
            return True

    def set_call_state(self, action):
        with self._lock:
            if action == "start" and self._state == "idle":
                self._state = "active"
                with self._chat_lock:
                    self._history = []
            elif action == "accept" and self._state == "ringing":
                self._state = "active"
            elif action == "decline" and self._state == "ringing":
                self._state = "idle"
            elif action == "end" and self._state in ("ringing", "active"):
                self._state = "idle"
            else:
                raise ValueError("That call action is not available in the current state.")
            self._last_seen = time.monotonic()
            return self._state

    def current_state(self):
        with self._lock:
            now = time.monotonic()
            if self._state in ("ringing", "active") and now - self._last_seen > 60:
                self._state = "idle"
            elif self._state in ("ringing", "active"):
                self._last_seen = now
            return self._state

    def respond(self, text):
        import jarvis_ai

        if not isinstance(text, str) or not text.strip() or len(text) > MAX_MESSAGE_CHARS:
            raise ValueError(f"Message must be 1-{MAX_MESSAGE_CHARS} characters.")
        with self._lock:
            if self._state != "active":
                raise RuntimeError("Start or answer a call first.")
        system = (
            jarvis_ai.SYS_CHAT
            + " This is a private phone voice conversation. Be concise and natural. "
              "Do not claim to control the laptop or phone; this page is for conversation only."
        )
        with self._chat_lock:
            if self.message_handler is not None:
                answer = self.message_handler(text)
                if not isinstance(answer, str) or not answer.strip():
                    raise RuntimeError("JARVIS didn't return a reply for this phone request.")
                return answer.strip()
            messages = self._history[-10:] + [{"role": "user", "content": text}]
            answer = jarvis_ai.ai_complete(
                jarvis_ai.llm_cfg(), messages, system, max_tokens=300, tier="fast")
            self._history = messages + [{"role": "assistant", "content": answer}]
            self._history = self._history[-12:]
        return answer

    @staticmethod
    def transcribe(audio):
        from jarvis_calls import _transcribe_local

        with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as recording:
            recording.write(audio)
            path = recording.name
        try:
            return _transcribe_local(path)
        finally:
            try:
                os.remove(path)
            except FileNotFoundError:
                pass
