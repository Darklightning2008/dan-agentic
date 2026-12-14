"""Telegram private-call bridge using a dedicated Telegram user account."""

import asyncio
import os
import tempfile
import threading
import time
import wave


VOICE_SAMPLE_RATE = 48000
TRANSCRIBE_SAMPLE_RATE = 16000
VAD_FRAME_SAMPLES = 320
VAD_SILENCE_SECONDS = 0.75
MAX_UTTERANCE_SECONDS = 15


class TelegramCallService:
    """Run an approved, per-call Telegram user session on a private worker loop."""

    def __init__(
        self,
        api_id,
        api_hash,
        phone,
        message_handler,
        auth_prompt,
        on_incoming,
        on_status,
        on_error,
        session_path,
    ):
        self.api_id = int(api_id)
        if self.api_id <= 0:
            raise ValueError("Telegram API ID must be a positive integer.")
        if not isinstance(api_hash, str) or not api_hash.strip():
            raise ValueError("Telegram API hash is required.")
        if not isinstance(phone, str) or not phone.strip():
            raise ValueError("A separate Telegram account phone number is required.")
        self.api_hash = api_hash.strip()
        self.phone = phone.strip()
        self.message_handler = message_handler
        self.auth_prompt = auth_prompt
        self.on_incoming = on_incoming
        self.on_status = on_status
        self.on_error = on_error
        self.session_path = session_path

        self._thread = None
        self._loop = None
        self._client = None
        self._calls = None
        self._stream = None
        self._active_user_id = None
        self._lock = threading.RLock()
        self._audio_lock = threading.Lock()
        self._pre_roll = []
        self._utterance = []
        self._call_transcript = []
        self._pending_summary_user_id = None
        self._speaking = False
        self._last_voice_at = 0.0
        self._processing = False
        self._stopping = threading.Event()

    def start(self):
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stopping.clear()
            self._thread = threading.Thread(
                target=self._thread_main,
                name="jarvis-telegram-calls",
                daemon=True,
            )
            self._thread.start()

    def _thread_main(self):
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(self._connect())
            self.on_status("ready", "Telegram calls are ready.")
            loop.run_forever()
        except Exception as error:
            self.on_error("Telegram call connection failed: " + str(error))
        finally:
            try:
                loop.run_until_complete(self._disconnect())
            except Exception as error:
                self.on_error("Couldn't close the Telegram call session cleanly: " + str(error))
            loop.close()
            self._loop = None
            self._calls = None
            self._client = None
            self._active_user_id = None

    def _ask_auth(self, kind, prompt):
        result = self.auth_prompt(kind, prompt)
        if not isinstance(result, str) or not result.strip():
            raise RuntimeError("Telegram sign-in was cancelled.")
        return result.strip()

    async def _connect(self):
        from telethon import TelegramClient
        from telethon.errors import SessionPasswordNeededError
        from pytgcalls import PyTgCalls, filters
        from pytgcalls.types import ChatUpdate, Device, Direction, StreamFrames
        from pytgcalls.types.raw import AudioParameters
        from pytgcalls.types.stream import ExternalMedia, MediaStream

        self._client = TelegramClient(self.session_path, self.api_id, self.api_hash)
        await self._client.connect()
        if not await self._client.is_user_authorized():
            sent_code = await self._client.send_code_request(self.phone)
            code = self._ask_auth("code", "Enter the Telegram sign-in code sent to your dedicated JARVIS account.")
            try:
                await self._client.sign_in(
                    self.phone, code, phone_code_hash=sent_code.phone_code_hash)
            except SessionPasswordNeededError:
                password = self._ask_auth(
                    "password", "Enter the Telegram two-step verification password.")
                await self._client.sign_in(password=password)

        self._calls = PyTgCalls(self._client)
        self._stream = MediaStream(
            ExternalMedia.AUDIO,
            AudioParameters(bitrate=VOICE_SAMPLE_RATE, channels=1),
        )

        @self._calls.on_update(filters.chat_update(ChatUpdate.Status.INCOMING_CALL))
        async def incoming_call(_client, update):
            user_id = int(update.chat_id)
            try:
                caller = await self._client.get_entity(user_id)
                name = getattr(caller, "first_name", "") or getattr(caller, "username", "")
            except Exception:
                name = ""
            self.on_incoming(user_id, name or "Telegram caller")

        ended_status = (ChatUpdate.Status.LEFT_CALL | ChatUpdate.Status.DISCARDED_CALL
                        | ChatUpdate.Status.BUSY_CALL)

        @self._calls.on_update(filters.chat_update(ended_status))
        async def call_ended(_client, update):
            self._finish_call(int(update.chat_id))

        @self._calls.on_update(
            filters.stream_frame(Direction.INCOMING, Device.MICROPHONE))
        async def incoming_audio(_client, update: StreamFrames):
            if int(update.chat_id) != self._active_user_id:
                return
            for frame in update.frames:
                self._accept_audio_frame(int(update.chat_id), frame.frame)

        await self._calls.start()

    async def _disconnect(self):
        calls, self._calls = self._calls, None
        client, self._client = self._client, None
        active_user_id = self._active_user_id
        try:
            if calls is not None and active_user_id is not None:
                await calls.leave_call(active_user_id)
        finally:
            if active_user_id is not None:
                self._finish_call(active_user_id)
            if client is not None and client.is_connected():
                await client.disconnect()

    def _submit(self, coroutine, operation):
        loop = self._loop
        if loop is None or not loop.is_running():
            self.on_error("Telegram calls are not connected.")
            coroutine.close()
            return None
        future = asyncio.run_coroutine_threadsafe(coroutine, loop)

        def completed(result):
            try:
                result.result()
            except Exception as error:
                self.on_error(f"Telegram {operation} failed: {error}")

        future.add_done_callback(completed)
        return future

    async def _answer_incoming(self, user_id, accept):
        if self._calls is None:
            raise RuntimeError("Telegram calls are not connected.")
        if not accept:
            await self._calls._app.discard_call(user_id, is_missed=False)
            self.on_status("idle", "Incoming Telegram call declined.")
            return
        if self._pending_summary_user_id is not None:
            await self._calls._app.discard_call(user_id, is_missed=False)
            self.on_error("A new Telegram call was declined while the previous call was being summarized.")
            return
        if self._active_user_id is not None:
            raise RuntimeError("Another Telegram call is already active.")
        await self._calls.play(user_id, self._stream)
        self._active_user_id = user_id
        self.on_status("active", "Telegram call connected.")

    def answer_incoming(self, user_id, accept):
        return self._submit(self._answer_incoming(int(user_id), bool(accept)), "call answer")

    async def _call_user(self, target):
        if self._calls is None:
            raise RuntimeError("Telegram calls are not connected.")
        if self._active_user_id is not None or self._pending_summary_user_id is not None:
            raise RuntimeError("Wait for the previous Telegram call to finish before calling again.")
        entity = await self._client.get_entity(target)
        user_id = int(entity.id)
        name = (getattr(entity, "first_name", "") or getattr(entity, "username", "")
                or "Telegram contact")
        self._active_user_id = user_id
        self.on_status("calling", f"Calling {name} on Telegram…")
        try:
            await self._calls.play(user_id, self._stream)
            self.on_status("active", f"Telegram call connected to {name}.")
        except Exception:
            if self._active_user_id == user_id:
                self._active_user_id = None
            raise

    def call_user(self, target):
        target = str(target).strip()
        if not target or len(target) > 128:
            raise ValueError("Enter a Telegram @username or numeric user ID.")
        if target.startswith("@"):
            target = target[1:]
        if not (target.isdecimal() or all(char.isalnum() or char == "_" for char in target)):
            raise ValueError("Use a Telegram @username or numeric user ID.")
        return self._submit(self._call_user(target), "outgoing call")

    async def _hang_up(self):
        if self._calls is None or self._active_user_id is None:
            raise RuntimeError("There is no active Telegram call.")
        user_id = self._active_user_id
        await self._calls.leave_call(user_id)
        self._finish_call(user_id)

    def _finish_call(self, user_id):
        with self._audio_lock:
            if user_id != self._active_user_id:
                return
            self._active_user_id = None
            pending = self._processing
            if pending:
                self._pending_summary_user_id = user_id
                transcript = None
            else:
                transcript = self._call_transcript
                self._call_transcript = []
            self._pre_roll.clear()
            self._utterance.clear()
            self._speaking = False
            if not pending:
                self._processing = False
        self.on_status("idle", "Telegram call ended.")
        if transcript is not None:
            self._emit_call_summary(transcript)

    def _emit_call_summary(self, transcript):
        if not transcript:
            return
        from jarvis_calls import summarize_transcript

        summary = summarize_transcript("\n".join(transcript))
        if summary:
            self.on_status("summary", summary)

    def _finish_pending_summary(self, user_id):
        with self._audio_lock:
            if self._pending_summary_user_id != user_id:
                return
            self._pending_summary_user_id = None
            transcript = self._call_transcript
            self._call_transcript = []
        self._emit_call_summary(transcript)

    def hang_up(self):
        return self._submit(self._hang_up(), "hang-up")

    def stop(self):
        self._stopping.set()
        loop = self._loop
        thread = self._thread
        if loop and loop.is_running():
            future = asyncio.run_coroutine_threadsafe(self._disconnect(), loop)
            try:
                future.result(timeout=10)
            except Exception as error:
                self.on_error("Couldn't disconnect Telegram calls: " + str(error))
            loop.call_soon_threadsafe(loop.stop)
        if thread:
            thread.join(timeout=12)
        self._thread = None

    def _accept_audio_frame(self, user_id, raw_frame):
        try:
            import numpy as np
            try:
                import webrtcvad
            except ImportError:
                webrtcvad = None
            samples = np.frombuffer(raw_frame, dtype=np.int16)
            if not samples.size:
                return
            mono_16k = samples[::3].astype(np.int16, copy=False)
            if webrtcvad is not None and not hasattr(self, "_vad"):
                self._vad = webrtcvad.Vad(2)
            vad = getattr(self, "_vad", None)
            now = time.monotonic()
            with self._audio_lock:
                if user_id != self._active_user_id or self._processing or self._speaking:
                    return
                for start in range(0, len(mono_16k) - VAD_FRAME_SAMPLES + 1, VAD_FRAME_SAMPLES):
                    frame = mono_16k[start:start + VAD_FRAME_SAMPLES].tobytes()
                    block = mono_16k[start:start + VAD_FRAME_SAMPLES]
                    voiced = (vad.is_speech(frame, TRANSCRIBE_SAMPLE_RATE) if vad is not None
                              else float(np.sqrt(np.mean(block.astype(np.float32) ** 2))) >= 500)
                    if voiced:
                        if not self._speaking:
                            self._utterance = list(self._pre_roll)
                            self._speaking = True
                        self._last_voice_at = now
                    if self._speaking:
                        self._utterance.append(frame)
                        duration = len(self._utterance) * VAD_FRAME_SAMPLES / TRANSCRIBE_SAMPLE_RATE
                        if (not voiced and now - self._last_voice_at >= VAD_SILENCE_SECONDS) or \
                                duration >= MAX_UTTERANCE_SECONDS:
                            utterance = b"".join(self._utterance)
                            self._utterance.clear()
                            self._speaking = False
                            self._processing = True
                            threading.Thread(
                                target=self._transcribe_and_respond,
                                args=(user_id, utterance),
                                name="jarvis-telegram-transcript",
                                daemon=True,
                            ).start()
                            break
                    else:
                        self._pre_roll.append(frame)
                        self._pre_roll = self._pre_roll[-10:]
        except (ImportError, ValueError, BufferError) as error:
            self.on_error("Telegram call audio processing failed: " + str(error))

    def _transcribe_and_respond(self, user_id, pcm_audio):
        path = None
        try:
            from jarvis_calls import _transcribe_local

            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as audio_file:
                path = audio_file.name
            with wave.open(path, "wb") as recording:
                recording.setnchannels(1)
                recording.setsampwidth(2)
                recording.setframerate(TRANSCRIBE_SAMPLE_RATE)
                recording.writeframes(pcm_audio)
            transcript = _transcribe_local(path).strip()
            if not transcript:
                return
            with self._audio_lock:
                if user_id in (self._active_user_id, self._pending_summary_user_id):
                    self._call_transcript.append("Caller: " + transcript)
                    self._call_transcript = self._call_transcript[-200:]
            reply = self.message_handler(transcript)
            if not isinstance(reply, str) or not reply.strip():
                raise RuntimeError("JARVIS didn't produce a reply to the Telegram call.")
            with self._audio_lock:
                if user_id in (self._active_user_id, self._pending_summary_user_id):
                    self._call_transcript.append("JARVIS: " + reply.strip())
                    self._call_transcript = self._call_transcript[-200:]
            self.on_status("transcript", transcript)
            future = self._submit(self._speak_reply(user_id, reply.strip()), "voice reply")
            if future is not None:
                future.result(timeout=120)
        except (OSError, RuntimeError, ValueError) as error:
            self.on_error("Couldn't respond to Telegram call audio: " + str(error))
        except TimeoutError:
            self.on_error("The Telegram voice reply timed out.")
        finally:
            if path:
                try:
                    os.remove(path)
                except FileNotFoundError:
                    pass
                except OSError as error:
                    self.on_error("Couldn't delete the temporary Telegram audio: " + str(error))
            with self._audio_lock:
                self._processing = False
            self._finish_pending_summary(user_id)

    async def _speak_reply(self, user_id, text):
        import av
        import edge_tts
        import numpy as np

        from jarvis_core import CURRENT, VOICES

        voice, rate, pitch = VOICES[CURRENT["voice"]]
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as audio_file:
            path = audio_file.name
        try:
            await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(path)
            samples = []
            with av.open(path) as container:
                resampler = av.AudioResampler(
                    format="s16", layout="mono", rate=VOICE_SAMPLE_RATE)
                for decoded in container.decode(audio=0):
                    for frame in resampler.resample(decoded):
                        samples.append(frame.to_ndarray().reshape(-1))
                for frame in resampler.resample(None):
                    samples.append(frame.to_ndarray().reshape(-1))
            if not samples:
                raise RuntimeError("Telegram voice reply had no decoded audio.")
            pcm = np.concatenate(samples).astype(np.int16, copy=False).tobytes()
            frame_bytes = (VOICE_SAMPLE_RATE // 50) * 2
            for offset in range(0, len(pcm), frame_bytes):
                if user_id != self._active_user_id or self._calls is None:
                    return
                frame = pcm[offset:offset + frame_bytes]
                if len(frame) < frame_bytes:
                    frame += b"\x00" * (frame_bytes - len(frame))
                await self._calls.send_frame(user_id, self._device_microphone(), frame)
                await asyncio.sleep(0.02)
        finally:
            try:
                os.remove(path)
            except FileNotFoundError:
                pass
            except OSError as error:
                self.on_error("Couldn't delete the temporary Telegram voice reply: " + str(error))

    @staticmethod
    def _device_microphone():
        from pytgcalls.types import Device

        return Device.MICROPHONE
