"""Local document and audio intake for explicitly selected files."""
from pathlib import Path
import wave

MAX_DOCUMENT_BYTES = 12_000_000
MAX_TEXT = 20_000


def read_document_text(path, *, open_document=None):
    path = Path(path)
    kind = path.suffix.casefold().removeprefix(".")
    if kind not in {"pdf", "png", "jpg", "jpeg"}:
        raise ValueError("Choose a PDF, PNG or JPEG file.")
    with path.open("rb") as source:
        data = source.read(MAX_DOCUMENT_BYTES + 1)
    if not data or len(data) > MAX_DOCUMENT_BYTES:
        raise ValueError("Choose a nonempty document up to 12 MB.")
    if open_document is None:
        try:
            import pymupdf
        except ImportError as error:
            raise RuntimeError("Install PyMuPDF for local document extraction.") from error
        open_document = pymupdf.open
    pages = []
    with open_document(stream=data, filetype=kind) as document:
        if not 1 <= len(document) <= 10:
            raise ValueError("Select a document with 1 to 10 pages.")
        remaining = MAX_TEXT
        for index, page in enumerate(document, 1):
            text = page.get_text().strip()
            ocr = not text
            if ocr:
                if page.rect.width * page.rect.height > 4_000_000:
                    raise ValueError(f"Page {index} is too large for local OCR. Crop or resize it first.")
                try:
                    textpage = page.get_textpage_ocr(language="eng", dpi=150, full=True)
                    text = page.get_text(textpage=textpage).strip()
                except (RuntimeError, OSError) as error:
                    raise RuntimeError(
                        f"Local OCR could not read page {index}. Check that Tesseract and English data are installed."
                    ) from error
            pages.append({"page": index, "ocr": ocr, "text": text[:remaining],
                          "truncated": len(text) > remaining})
            remaining -= len(pages[-1]["text"])
    return pages


def transcribe_voice_note(path, transcribe):
    path = Path(path)
    if path.suffix.casefold() != ".wav":
        raise ValueError("Choose a PCM WAV voice note.")
    try:
        with wave.open(str(path), "rb") as recording:
            if not 0 < recording.getnframes() <= recording.getframerate() * 300:
                raise ValueError("Choose a voice note of up to five minutes.")
            if recording.getnchannels() > 2 or recording.getframerate() > 48_000:
                raise ValueError("Choose a mono or stereo WAV up to 48 kHz.")
    except (EOFError, wave.Error) as error:
        raise ValueError("The file is not a readable PCM WAV recording.") from error
    text = transcribe(str(path))
    if not text or not text.strip():
        raise RuntimeError("The local speech model did not return a clear transcript.")
    return text.strip()[:MAX_TEXT]

def receipt_fields(pages):
    """Return candidates for explicit receipt labels with page and line evidence."""
    import re
    from decimal import Decimal

    aliases = {"total": "total", "grand total": "total", "receipt total": "total",
               "subtotal": "subtotal", "tax": "tax", "vat": "tax"}
    pattern = re.compile(
        r"\s*(grand total|receipt total|total|subtotal|tax|vat)\s*(?::\s*|\s+)"
        r"(?:(AED|USD|EUR|GBP|INR)\s+)?"
        r"(\d{1,3}(?:,\d{3})+(?:\.\d{2})?|\d{1,12}(?:\.\d{2})?)"
        r"(?:\s+(AED|USD|EUR|GBP|INR))?\s*", re.I,
    )
    matches = {field: [] for field in ("subtotal", "tax", "total")}
    for page in pages:
        for number, line in enumerate(page["text"].splitlines(), 1):
            match = pattern.fullmatch(line)
            if match:
                label, prefix, amount, suffix = match.groups()
                currency = (prefix or suffix or "").upper()
                if prefix and suffix and prefix.upper() != suffix.upper():
                    continue
                matches[aliases[label.lower()]].append({
                    "amount": Decimal(amount.replace(",", "")), "currency": currency,
                    "page": page["page"], "line": number, "ocr": page["ocr"],
                })
    return matches
