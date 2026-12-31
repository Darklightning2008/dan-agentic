"""Speech recognition, voice capture, and text-to-speech."""

import asyncio, ctypes, json, math, os, re, tempfile, threading, time
import ctypes.wintypes
from collections import deque

try:
    import speech_recognition as sr
except Exception:
    sr = None

try:
    import pyttsx3
except Exception:
    pyttsx3 = None

try:
    import sounddevice as sd
    import numpy as np
except Exception:
    sd = None

try:
    import edge_tts
except Exception:
    edge_tts = None
from dan_core import (
    CURRENT,
    HERE,
    MUTED,
    QObject,
    SYSTEM,
    Signal,
    VOICES,
    _HOME,
    load_conf,
    noisereduce,
    read_api_secret,
    update_conf,
    webrtcvad,
)

_whisper_lock = threading.Lock()

SR = 16000
DEFAULT_WHISPER_MODEL = "base.en"

class CopilotKeyListener:
    """Listen for Win+Shift+F23 without binding the Calculator key."""
    VK_F23 = 0x86
    MOD_WIN_SHIFT = 0x0008 | 0x0004
    MOD_NOREPEAT = 0x4000
    WM_HOTKEY = 0x0312
    WM_QUIT = 0x0012
    HOTKEY_ID = 0x4A41

    def __init__(self, pressed, status):
        self.pressed = pressed
        self.status = status
        self.thread_id = None
        self.ready = threading.Event()
        self.thread = threading.Thread(target=self._run, name="dan-copilot-key", daemon=True)
        self._held = False

    def start(self):
        self.thread.start()

    def stop(self):
        self.ready.wait(timeout=1)
        if self.thread_id is not None:
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            user32.PostThreadMessageW(self.thread_id, self.WM_QUIT, 0, 0)
            self.thread.join(timeout=1)

    def _consume(self, key, event, state):
        if key != self.VK_F23:
            return False
        if event in (0x101, 0x105):  # normal/system key up
            held, self._held = self._held, False
            return held
        if event not in (0x100, 0x104):
            return False
        if self._held:
            return True
        def down(vk):
            return bool(state(vk) & 0x8000)
        if (down(0x5B) or down(0x5C)) and down(0x10) and not (down(0x11) or down(0x12)):
            self._held = True
            self.pressed()
            return True
        return False

    def _fallback(self, user32, kernel32):
        # Windows can reserve the chord. Forward all unrelated events immediately.
        pointer = ctypes.c_void_p
        result = ctypes.c_ssize_t
        callback = ctypes.WINFUNCTYPE(result, ctypes.c_int, ctypes.c_size_t, pointer)
        user32.CallNextHookEx.argtypes = [pointer, ctypes.c_int, ctypes.c_size_t, pointer]
        user32.CallNextHookEx.restype = result
        user32.SetWindowsHookExW.argtypes = [ctypes.c_int, callback, pointer, ctypes.c_uint]
        user32.SetWindowsHookExW.restype = pointer
        user32.UnhookWindowsHookEx.argtypes = [pointer]
        kernel32.GetModuleHandleW.restype = pointer

        @callback
        def handle(code, event, data):
            if code == 0 and self._consume(ctypes.c_uint.from_address(data).value,
                                            event, user32.GetAsyncKeyState):
                return 1
            return user32.CallNextHookEx(None, code, event, data)

        hook = user32.SetWindowsHookExW(13, handle, kernel32.GetModuleHandleW(None), 0)
        return hook, handle  # keep callback alive through UnhookWindowsHookEx

    def _run(self):
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        msg = ctypes.wintypes.MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
        self.thread_id = kernel32.GetCurrentThreadId()
        self.ready.set()

        hook = None
        if not user32.RegisterHotKey(None, self.HOTKEY_ID,
                                     self.MOD_NOREPEAT | self.MOD_WIN_SHIFT, self.VK_F23):
            hook, callback = self._fallback(user32, kernel32)
            if not hook:
                self.status(f"Copilot key unavailable (Windows error {ctypes.get_last_error()}). "
                            "Use the chat microphone.")
                return
        try:
            self.status("Copilot key ready. Press it to speak to DAN.")
            while True:
                result = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if result == 0:
                    break
                if result == -1:
                    error = ctypes.get_last_error()
                    self.status(f"Copilot key listener stopped: Windows error {error}.")
                    break
                if not hook and msg.message == self.WM_HOTKEY and msg.wParam == self.HOTKEY_ID:
                    self.pressed()
        finally:
            if hook:
                user32.UnhookWindowsHookEx(hook)
            else:
                user32.UnregisterHotKey(None, self.HOTKEY_ID)


WAKE_RE = re.compile(r"^\W*(?:(?:hey|hi|hay|ok|okay)\s+)?(?:dan|jarvis|jarvas|jarvice|jarviss|jarves|javis|jervis|travis|service)\b"
                     r"(?:'s)?[\s,.:;!?-]*", re.I)

_BAND_CACHE = {}

def band_db(block):
    """Measure 300-3400 Hz loudness so low rumble and high-frequency hiss count less."""
    samples = np.asarray(block, dtype=np.float32).reshape(-1)
    window, band = _BAND_CACHE.get(samples.size, (None, None))
    if window is None:
        window = np.hanning(samples.size).astype(np.float32)
        freqs = np.fft.rfftfreq(samples.size, 1.0 / SR)
        band = (freqs >= 300) & (freqs <= 3400)
        _BAND_CACHE[samples.size] = window, band
    spectrum = np.abs(np.fft.rfft(samples * window)) ** 2
    return 10.0 * math.log10(float(np.mean(spectrum[band])) / samples.size + 1.0)

def _highpass(audio):
    try:
        from scipy.signal import butter, sosfilt
        return sosfilt(butter(2, 90, btype="highpass", fs=SR, output="sos"), audio).astype(np.float32)
    except ImportError:
        return audio

def prepare_speech_audio(raw, noise_clip=None, snr_db=None):
    """Reduce steady room noise before normalizing audio for speech models."""
    audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
    if not audio.size:
        return audio
    audio -= float(audio.mean())
    audio = _highpass(audio)
    if (noisereduce is not None and noise_clip is not None and snr_db is not None and snr_db < 16
            and load_conf().get("denoise", True)):
        clip = _highpass(np.asarray(noise_clip, dtype=np.float32))
        if clip.size >= 2048:
            audio = noisereduce.reduce_noise(
                y=audio, sr=SR, y_noise=clip, stationary=True, prop_decrease=0.8, n_fft=512).astype(np.float32)

    frame_size = 320  # 20 ms at 16 kHz
    usable = audio.size - audio.size % frame_size
    if usable >= frame_size * 3 and (snr_db is None or snr_db < 20):
        frames = audio[:usable].reshape(-1, frame_size)
        rms = np.sqrt(np.mean(frames * frames, axis=1))
        if noise_clip is not None and np.asarray(noise_clip).size >= frame_size * 3:
            noise = np.asarray(noise_clip, dtype=np.float32)
            noise = noise[:noise.size - noise.size % frame_size].reshape(-1, frame_size)
            floor = float(np.percentile(np.sqrt(np.mean(noise * noise, axis=1)), 65))
        else:
            floor = float(np.percentile(rms, 20))
        threshold = max(40.0, floor * 1.35)
        gains = np.clip((rms - threshold * 0.35) / threshold, 0.35, 1.0)
        gains = np.convolve(np.pad(gains, (1, 1), mode="edge"), [0.2, 0.6, 0.2], mode="valid")
        frames *= gains[:, None]

    peak = float(np.max(np.abs(audio)))
    if peak > 0 and (snr_db is None or snr_db >= 4):
        audio *= min(8.0, 24000.0 / peak)
    return np.clip(audio, -32768, 32767) / 32768.0

def apply_voice_word_map(text):
    mapping = load_conf().get("voice_word_map", {})
    if not isinstance(mapping, dict):
        return text
    replacements = {}
    for source, target in mapping.items():
        if isinstance(source, str) and source.strip() and isinstance(target, str) and target.strip():
            replacements[source.casefold()] = (source, target)
    if not replacements:
        return text
    phrases = sorted((source for source, _ in replacements.values()), key=len, reverse=True)
    pattern = r"(?<!\w)(?:" + "|".join(re.escape(p).replace(r"\ ", r"\s+") for p in phrases) + r")(?!\w)"
    return re.sub(pattern, lambda match: replacements[match.group().casefold()][1], text, flags=re.I)

class Voice(QObject):
    model = None
    whisper = None
    whisper_loading = False
    whisper_error = None
    BLOCK = 1280                       # 80 ms at 16 kHz - what openWakeWord expects

    heard = Signal(str)                # a recognised command
    failed = Signal(str)               # spoken error
    woke = Signal(bool)                # started listening (True = by wake word)
    status = Signal(str)               # silent notices (bubble only)
    copilot_pressed = Signal()
    silence = Signal()

    def __init__(self):
        super().__init__()
        cf = load_conf()
        self._trigger = threading.Event()   # push-to-talk
        self._kick = threading.Event()
        self._cal = threading.Event()
        self.suppress_until = 0.0           # ignore the wake word while DAN is speaking
        self._cool = 0.0
        self.oww = None
        self.wake_active = bool(cf.get("wake_word", True))
        self.threshold = float(cf.get("wake_threshold", 0.5))
        try:
            floor = cf.get("noise_floor_db")
            self.floor_db = float(floor) if floor is not None else None
        except (TypeError, ValueError):
            self.floor_db = None
        try:
            self.margin_db = float(cf.get("vad_margin_db", 8.0))
        except (TypeError, ValueError):
            self.margin_db = 8.0
        self.vad = None
        if webrtcvad is not None:
            try:
                aggressiveness = int(cf.get("vad_aggressiveness", 2))
            except (TypeError, ValueError):
                aggressiveness = 2
            self.vad = webrtcvad.Vad(max(0, min(3, aggressiveness)))
        self._relisten_ok = False
        self._lowmic_warned = False
        self._started = False
        self.hotkey_listener = None

    def _track(self, db, speech):
        if self.floor_db is None:
            self.floor_db = db
        elif db < self.floor_db:
            self.floor_db += (db - self.floor_db) * 0.5
        else:
            self.floor_db += (db - self.floor_db) * (0.004 if speech else 0.03)

    def _is_speech(self, block, db, started):
        if self.floor_db is None or db < self.floor_db + self.margin_db - (3.0 if started else 0.0):
            return False
        if self.vad is None:
            return True
        pcm = np.asarray(block, dtype=np.int16).tobytes()
        votes = 0
        frames = 0
        for offset in range(0, len(pcm) - 639, 640):
            frames += 1
            votes += bool(self.vad.is_speech(pcm[offset:offset + 640], SR))
        return votes >= (1 if started else 2) and frames > 0

    def _measure_floor(self, stream):
        levels = [band_db(stream.read(self.BLOCK)[0].reshape(-1)) for _ in range(10)]
        self.floor_db = float(np.percentile(levels, 25))
        update_conf(noise_floor_db=round(self.floor_db, 1))

    def calibrate(self):
        if not sd:
            return self.failed.emit("Install sounddevice and numpy for voice capture.")
        self._cal.set()
        self._kick.set()

    @staticmethod
    def vosk_text(raw, rate):
        """Offline recognition if a 'vosk-model-*' folder sits next to this script (or in your home folder).
        Returns None when Vosk/model isn't available or its result confidence is low."""
        try:
            if Voice.model is None:
                Voice.model = False
                import vosk
                vosk.SetLogLevel(-1)
                for base in (HERE, _HOME):
                    for d in sorted(os.listdir(base)):
                        if d.startswith("vosk-model") and os.path.isdir(os.path.join(base, d)):
                            Voice.model = vosk.Model(os.path.join(base, d))
                            break
                    if Voice.model:
                        break
            if not Voice.model:
                return None
            import vosk
            rec = vosk.KaldiRecognizer(Voice.model, rate)
            rec.SetWords(True)
            rec.AcceptWaveform(raw)
            result = json.loads(rec.FinalResult())
            text = result.get("text", "").strip()
            words = result.get("result") or []
            if text and words and sum(w.get("conf", 0.0) for w in words) / len(words) < 0.35:
                return None
            return text or None
        except Exception:
            return None

    @staticmethod
    def _load_whisper_model(status=None):
        with _whisper_lock:
            if Voice.whisper is not None or Voice.whisper_loading:
                return
            Voice.whisper_loading = True
        try:
            from faster_whisper import WhisperModel
            model = WhisperModel(load_conf().get("whisper_model", DEFAULT_WHISPER_MODEL),
                                 device="cpu", compute_type="int8")
        except Exception as e:
            Voice.whisper = False
            Voice.whisper_error = str(e)
            if status is not None:
                status.emit("Offline speech model unavailable; using other recognition: " + str(e)[:100])
        else:
            Voice.whisper = model
            Voice.whisper_error = None
            if status is not None:
                status.emit("Offline speech recognition is ready.")
        finally:
            Voice.whisper_loading = False

    @staticmethod
    def _whisper_model():
        if Voice.whisper is None and not Voice.whisper_loading:
            threading.Thread(target=Voice._load_whisper_model, daemon=True).start()
        deadline = time.monotonic() + 0.35
        while Voice.whisper_loading and time.monotonic() < deadline:
            time.sleep(0.1)
        if Voice.whisper_loading:
            raise RuntimeError("Offline speech model is still loading.")
        return Voice.whisper if Voice.whisper else None

    @staticmethod
    def whisper_text(audio):
        """Return a confident English transcript, or None so another engine can try."""
        model = Voice._whisper_model()
        if model is None:
            return None
        lang = load_conf().get("whisper_lang", "en")
        lang = None if lang in ("", "auto", None) else lang
        segments, _ = model.transcribe(
            audio, language=lang, beam_size=3, temperature=0.0,
            compression_ratio_threshold=2.0, log_prob_threshold=-0.8, no_speech_threshold=0.5,
            hotwords="DAN, CSV, Excel, invoice, invoice email, Gmail, quote, price list, policies, Desktop, Downloads, inventory, workflow, fulfillment",
            vad_filter=True,
            vad_parameters=dict(threshold=0.5, min_silence_duration_ms=450, speech_pad_ms=250),
            condition_on_previous_text=False,
            without_timestamps=True,
            initial_prompt=("DAN. Common commands: open Chrome, open downloads, create or delete a "
                            "file or folder, search the web."))
        results = list(segments)
        text = " ".join(segment.text.strip() for segment in results).strip()
        if not text:
            return None
        if (re.sub(r"[^\w' ]+", "", text.lower()).strip() in
                {"you", "thank you", "thanks", "bye", "the", "uh", "um", "hmm", "okay", "ok"}):
            return None
        words = text.lower().split()
        if len(words) >= 6 and len(set(words)) <= 2:
            return None
        avg_logprob = sum(segment.avg_logprob for segment in results) / len(results)
        if max(segment.no_speech_prob for segment in results) > 0.6 or avg_logprob < -0.95:
            return None
        return text

    def start(self):
        if self._started:
            return
        self._started = True
        threading.Thread(target=Voice._load_whisper_model, daemon=True).start()
        if SYSTEM == "Windows":
            self.hotkey_listener = CopilotKeyListener(self.copilot_pressed.emit, self.status.emit)
            self.hotkey_listener.start()
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self):
        if self.hotkey_listener is not None:
            self.hotkey_listener.stop()
            self.hotkey_listener = None

    def trigger(self):
        """Push-to-talk (menu / chat mic button): listen for one command now."""
        if not sd:
            return self.failed.emit("Install sounddevice and numpy for voice capture.")
        self._trigger.set(); self._kick.set()
        self.status.emit("Listening now. Speak your command.")

    def continue_once(self):
        if not sd:
            return self.failed.emit("Install sounddevice and numpy for voice capture.")
        self._trigger.set(); self._kick.set()
        self.status.emit("Listening for your reply; no wake word needed.")

    def set_wake(self, on):
        self.wake_active = bool(on)
        update_conf(wake_word=bool(on))
        if on:
            self._kick.set()

    def _want(self):
        return self._trigger.is_set() or self._cal.is_set() or (self.oww is not None and self.wake_active)

    # -- wake-word model ------------------------------------------------------
    def _load_oww(self):
        if not self.wake_active:
            return
        try:
            from openwakeword.model import Model
        except Exception as e:
            self.oww = None
            return self.status.emit(
                f"Hey DAN wake-word detection is unavailable: OpenWakeWord could not be imported ({e}). "
                "Push-to-talk remains available.")

        model_path = os.path.join(HERE, "hey_DAN.onnx")
        try:
            m = Model(wakeword_models=[model_path], inference_framework="onnx")
        except Exception as e:
            self.oww = None
            return self.status.emit(
                f"Couldn't load the Hey DAN wake-word model at {model_path}: {e}. "
                "Push-to-talk remains available.")
        self.oww = m
        self.status.emit("Hey DAN wake-word detection is ready.")
        self._kick.set()

    # -- main loop --------------------------------------------------------------
    def _loop(self):
        if not sd:
            return self.status.emit("Install sounddevice and numpy for voice.")
        if self.wake_active:
            threading.Thread(target=self._load_oww, daemon=True).start()
        while True:
            try:
                if not self._want():
                    self._kick.clear()
                    if not self._want():
                        self._kick.wait()
                self._session()
            except Exception as e:
                self.failed.emit("Mic problem: " + str(e)[:60])
                self._trigger.clear(); self._cal.clear()
                time.sleep(2)

    def _session(self):
        with sd.InputStream(samplerate=SR, channels=1, dtype="int16", blocksize=self.BLOCK) as st:
            if self.floor_db is None:
                self._measure_floor(st)
            while True:
                if not self._want():
                    return                                  # closes the mic when nothing needs it
                if self._cal.is_set():
                    self._calibrate(st)
                    continue
                data, _ = st.read(self.BLOCK)
                block = data.reshape(-1)
                db = band_db(block)
                manual = self._trigger.is_set()
                hit = False
                if not manual:
                    now = time.time()
                    if now < self.suppress_until or now < self._cool or self.oww is None:
                        continue
                    scores = self.oww.predict(block)
                    score = max((float(value) for value in scores.values()), default=0.0)
                    hit = score >= self.threshold
                    if not hit:
                        self._track(db, self._is_speech(block, db, False))
                if manual or hit:
                    self._trigger.clear()
                    if hit:
                        self._relisten_ok = True
                    self.woke.emit(bool(hit))
                    self._record(st, by_wake=bool(hit))
                    self._cool = time.time() + 1.2
                    try:
                        if self.oww is not None:
                            self.oww.reset()
                    except Exception:
                        pass

    def _calibrate(self, stream):
        self._cal.clear()
        self.status.emit("Calibrating: stay quiet for 2 seconds...")
        quiet = [band_db(stream.read(self.BLOCK)[0].reshape(-1)) for _ in range(25)]
        floor = float(np.percentile(quiet, 60))
        self.status.emit("Now speak normally for 4 seconds: say, 'DAN, what is the time'.")
        speech = [band_db(stream.read(self.BLOCK)[0].reshape(-1)) for _ in range(50)]
        snr = float(np.percentile(speech, 90)) - floor
        self.floor_db = floor
        self.margin_db = float(np.clip(snr * 0.35, 5.0, 11.0))
        update_conf(noise_floor_db=round(floor, 1), vad_margin_db=round(self.margin_db, 1))
        if snr < 8:
            self.status.emit(f"Your voice is only {snr:.0f} dB above the background. Move closer to the mic, "
                             "raise the input level in Windows Sound settings, or reduce the noise and calibrate again.")
        else:
            self.status.emit(f"Calibrated: your voice is {snr:.0f} dB above the background. Sensitivity is set.")

    def _record(self, st, by_wake):
        cf = load_conf()
        block_secs = self.BLOCK / SR
        end_silence = math.ceil(max(1.2, float(cf.get("silence_secs", 1.2))) / block_secs)
        start_wait = max(1, int(float(cf.get("listen_secs", 10)) / block_secs))
        max_blocks = max(1, int(float(cf.get("max_command_secs", 30)) / block_secs))
        while time.time() < self.suppress_until:
            st.read(self.BLOCK)

        pre, noise_blocks = deque(maxlen=9), deque(maxlen=40)
        frames, speech_levels = [], []
        started = False
        loud_run = quiet_run = voiced = blocks_read = 0

        if by_wake:
            held, gap = [], 0
            for _ in range(8):
                data, _ = st.read(self.BLOCK)
                block = data.reshape(-1)
                db = band_db(block)
                speech = self._is_speech(block, db, False)
                blocks_read += 1
                held.append((block, db, speech))
                gap = 0 if speech else gap + 1
                if gap >= 2:
                    break
            if gap >= 2:
                for block, _, _ in held[-4:]:
                    pre.append(block)
            else:
                for block, db, speech in held:
                    frames.append(block)
                    if speech:
                        speech_levels.append(db)
                        voiced += 1
                started = True

        while blocks_read < max_blocks:
            data, _ = st.read(self.BLOCK)
            block = data.reshape(-1)
            db = band_db(block)
            speech = self._is_speech(block, db, started)
            blocks_read += 1

            if not started:
                pre.append(block)
                if speech:
                    loud_run += 1
                else:
                    loud_run = 0
                    noise_blocks.append(block)
                    self._track(db, False)
                if loud_run >= 2:
                    frames.extend(pre)
                    pre.clear()
                    started, voiced, quiet_run = True, loud_run, 0
                    speech_levels.append(db)
                elif blocks_read >= start_wait:
                    return self.silence.emit()
            else:
                frames.append(block)
                if speech:
                    voiced += 1
                    quiet_run = 0
                    speech_levels.append(db)
                else:
                    quiet_run += 1
                if quiet_run >= end_silence:
                    if voiced >= 4:
                        break
                    frames, speech_levels = [], []
                    started, loud_run, quiet_run, voiced = False, 0, 0, 0

        if not started or not frames or voiced < 4:
            return self.silence.emit()
        trim = max(0, quiet_run - 5)
        if trim:
            del frames[-trim:]
        raw = np.concatenate(frames)
        if raw.size < SR * 0.3:
            return self.silence.emit()

        noise_clip = np.concatenate(list(noise_blocks)) if len(noise_blocks) >= 4 else None
        speech_level = float(np.percentile(speech_levels, 80)) if speech_levels else band_db(raw)
        floor = self.floor_db if self.floor_db is not None else speech_level
        snr = speech_level - float(floor)
        if float(np.sqrt(np.mean(raw.astype(np.float32) ** 2))) < 250 and not self._lowmic_warned:
            self._lowmic_warned = True
            self.status.emit("Your microphone level looks low. Raise it in Windows Sound settings or speak closer.")
        threading.Thread(target=self._recognize, args=(raw.tobytes(), noise_clip, snr, by_wake),
                         daemon=True).start()

    def _deliver(self, text, by_wake):
        text = re.sub(r"\s+", " ", text).strip()
        text = re.sub(
            r"^(?:i am|i'm)\s+(?:go(?:ing|in)|gonna)\s+to\s+(open|launch|go to)\b",
            r"\1", text, flags=re.I)
        text = re.sub(r"(?:\s*,?\s+(?:you do|you know|etc(?:etera)?))+\s*[.!?]*$",
                      "", text, flags=re.I).strip()
        if by_wake:
            text = WAKE_RE.sub("", text, count=1).strip(" ,.:;!?-")
            if not text:
                if self._relisten_ok:
                    self._relisten_ok = False
                    self._trigger.set()
                    self._kick.set()
                else:
                    self.status.emit("I'm listening - what do you need?")
                return
        if text:
            self._relisten_ok = False
            self.heard.emit(apply_voice_word_map(text))

    def _recognize(self, raw, noise_clip, snr_db, by_wake):
        errors = []
        if not raw or not np.any(np.frombuffer(raw, dtype=np.int16)):
            return self.silence.emit()
        try:
            audio = prepare_speech_audio(raw, noise_clip, snr_db)
            if not audio.size:
                return self.silence.emit()
            pcm = (audio * 32767).astype(np.int16)
        except Exception as e:
            return self.failed.emit("Audio cleanup failed: " + str(e)[:100])

        try:
            key = os.environ.get("GROQ_API_KEY") or read_api_secret("groq_api_key")
            if key and load_conf().get("whisper_lang", "en") == "en":
                from operations.dan_groq_speech import transcribe_command

                text = transcribe_command(pcm.tobytes(), SR, key.strip())
                if text:
                    return self._deliver(text, by_wake)
        except (OSError, RuntimeError, ValueError):
            # The existing local recognizer handles provider errors and quota exhaustion.
            pass

        try:
            text = Voice.whisper_text(audio)
            if text:
                return self._deliver(text, by_wake)
        except Exception as e:
            errors.append("Whisper: " + str(e)[:80])
        if sr is not None:
            try:
                recognizer = sr.Recognizer()
                recognizer.operation_timeout = 8
                text = recognizer.recognize_google(
                    sr.AudioData(pcm.tobytes(), SR, 2), language=load_conf().get("stt_lang", "en-IN"))
                if text.strip():
                    return self._deliver(text, by_wake)
            except sr.UnknownValueError:
                pass
            except Exception as e:
                errors.append("Google: " + str(e)[:80])
        try:
            text = Voice.vosk_text(pcm.tobytes(), SR)
            if text:
                return self._deliver(text, by_wake)
        except Exception as e:
            errors.append("Vosk: " + str(e)[:80])

        if errors:
            self.failed.emit("Speech recognition failed: " + " | ".join(errors)[:150])
        else:
            self.status.emit("Sorry, I didn't catch that. Try speaking a little closer to the mic.")

_tts_lock = threading.Lock()

def _tones(seq, vol=0.25):
    """seq = [(freq_hz, seconds, gap_seconds)] -> plays a short chime."""
    fs = 22050
    parts = []
    for f, d, gap in seq:
        n = int(fs * d); i = np.arange(n)
        env = np.minimum(1, i / 250) * np.minimum(1, (n - i) / 250)
        parts += [np.sin(2 * np.pi * f * i / fs) * env * vol, np.zeros(int(fs * gap))]
    sd.play(np.concatenate(parts).astype("float32"), fs)

def ping():
    """Short 'I'm listening' blip when the wake word is heard."""
    if not sd or MUTED["v"]:
        return
    try:
        _tones([(880, 0.07, 0.02), (1320, 0.10, 0.0)], 0.18)
    except Exception:
        pass

def play_mp3(path, cancelled):
    mci = ctypes.windll.winmm.mciSendStringW

    def send(command):
        if mci(command, None, 0, 0):
            raise RuntimeError("Windows audio playback failed.")

    send(f'open "{path}" type mpegvideo alias dan_reply')
    try:
        if cancelled.is_set():
            return
        send("play dan_reply")
        mode = ctypes.create_unicode_buffer(64)
        while not cancelled.wait(0.05):
            if mci("status dan_reply mode", mode, len(mode), 0):
                raise RuntimeError("Could not check Windows audio playback.")
            if mode.value == "stopped":
                break
    finally:
        mci("stop dan_reply", None, 0, 0)
        mci("close dan_reply", None, 0, 0)


_edge_warned = False


def _speak_local(text, cancelled):
    if not pyttsx3 or cancelled.is_set():
        return False
    try:
        engine = pyttsx3.init()
        engine.setProperty("rate", 175)
        engine.say(text)
        engine.startLoop(False)
        try:
            while True:
                engine.iterate()
                if cancelled.wait(0.025) or not engine.isBusy():
                    break
        finally:
            if cancelled.is_set():
                engine.stop()
            engine.endLoop()
        return True
    except Exception:
        return False


def speak(text, *, finished=None):
    """Play a reply and return an event that interrupts synthesis or playback."""
    cancelled = threading.Event()
    if MUTED["v"] or not text.strip():
        if finished:
            finished()
        return cancelled

    def run():
        global _edge_warned
        try:
            with _tts_lock:
                if cancelled.is_set():
                    return
                if SYSTEM == "Windows" and len(text) <= 100 and _speak_local(text, cancelled):
                    return
                if edge_tts and SYSTEM == "Windows" and not cancelled.is_set():
                    try:
                        vid, rate, pitch = VOICES[CURRENT["voice"]]
                        voice_for_language = {
                            "Hindi": "hi-IN-MadhurNeural", "Arabic": "ar-AE-HamdanNeural",
                            "Spanish": "es-ES-AlvaroNeural", "French": "fr-FR-HenriNeural",
                        }
                        vid = voice_for_language.get(load_conf().get("assistant_language"), vid)
                        with tempfile.TemporaryDirectory(prefix="dan-tts-") as folder:
                            path = os.path.join(folder, "reply.mp3")

                            async def synthesize():
                                voice = edge_tts.Communicate(text, vid, rate=rate, pitch=pitch)
                                task = asyncio.create_task(asyncio.wait_for(voice.save(path), timeout=25))
                                while not task.done() and not cancelled.is_set():
                                    await asyncio.wait({task}, timeout=0.05)
                                if cancelled.is_set() and not task.done():
                                    task.cancel()
                                    try:
                                        await task
                                    except asyncio.CancelledError:
                                        pass
                                else:
                                    await task

                            asyncio.run(synthesize())
                            if not cancelled.is_set():
                                play_mp3(path, cancelled)
                        return
                    except Exception:
                        if not _edge_warned:
                            _edge_warned = True
                            print("[DAN] Neural speech failed. Using the local voice.")
                            traceback.print_exc()
                if not cancelled.is_set():
                    _speak_local(text, cancelled)
        finally:
            if finished:
                finished()

    threading.Thread(target=run, daemon=True).start()
    return cancelled
