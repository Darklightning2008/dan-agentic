"""Groq transcription for an already voice-gated PCM command."""
import io
import json
import uuid
import wave
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def transcribe_command(pcm, sample_rate, key):
    with io.BytesIO() as recording:
        with wave.open(recording, "wb") as wav:
            wav.setparams((1, 2, sample_rate, 0, "NONE", "not compressed"))
            wav.writeframes(pcm)
        audio = recording.getvalue()

    boundary = uuid.uuid4().hex
    fields = {"model": "whisper-large-v3", "language": "en", "temperature": "0",
              "response_format": "json"}
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, value in fields.items()
    ]
    parts.extend([
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="command.wav"\r\n'
        'Content-Type: audio/wav\r\n\r\n'.encode(),
        audio, f"\r\n--{boundary}--\r\n".encode(),
    ])
    request = Request(
        "https://api.groq.com/openai/v1/audio/transcriptions",
        data=b"".join(parts),
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=6) as response:
            result = json.loads(response.read(65_537))
    except HTTPError as error:
        raise RuntimeError(f"Groq returned HTTP {error.code}.") from None
    except (URLError, TimeoutError) as error:
        raise RuntimeError("Groq speech recognition was unavailable.") from error
    text = result.get("text") if isinstance(result, dict) else None
    return text.strip() if isinstance(text, str) else ""
