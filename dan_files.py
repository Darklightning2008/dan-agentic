"""Bounded Desktop file lookup and text/image extraction for explicit summaries."""

import base64
import difflib
import os
import re
import time
import zipfile
from xml.etree import ElementTree


MAX_FILE_BYTES = 30 * 1024 * 1024
MAX_ARCHIVE_BYTES = 40 * 1024 * 1024
MAX_TEXT_CHARS = 30000
MAX_IMAGE_PIXELS = 40000000
SUPPORTED_TEXT = {
    ".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".jsonl", ".html", ".htm", ".xml",
    ".yaml", ".yml", ".toml", ".ini", ".cfg", ".log", ".rtf", ".py", ".js", ".jsx", ".ts", ".tsx",
    ".css", ".c", ".h", ".cpp", ".hpp", ".java", ".cs", ".go", ".rs", ".sql", ".sh", ".bat",
    ".ps1", ".ipynb",
}
SUPPORTED_IMAGES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
SUPPORTED_OFFICE = {".docx", ".pptx", ".xlsx", ".odt", ".odp", ".ods"}
SAFE_OPEN_EXTENSIONS = {
    ".txt", ".md", ".markdown", ".csv", ".tsv", ".json", ".jsonl", ".yaml", ".yml", ".toml",
    ".ini", ".cfg", ".log", ".rtf", ".ipynb", ".pdf", ".docx", ".pptx", ".xlsx", ".odt",
    ".odp", ".ods", ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff",
    ".mp3", ".wav", ".m4a", ".mp4", ".mkv", ".mov", ".avi", ".zip",
}


class AmbiguousFileError(RuntimeError):
    def __init__(self, matches):
        self.matches = matches
        super().__init__("I found more than one matching Desktop file.")


class FileSearchError(RuntimeError):
    pass


def _walk_files(root, max_files=20000, budget=4):
    root = os.path.realpath(root)
    if not os.path.isdir(root):
        raise FileNotFoundError(f"I couldn't find the folder: {root}")
    started = time.monotonic()
    seen = 0
    skipped = {"node_modules", "__pycache__", "venv", ".git", "$recycle.bin"}
    for current, directories, filenames in os.walk(root, followlinks=False):
        directories[:] = [name for name in directories
                          if not name.startswith(".") and name.casefold() not in skipped
                          and not os.path.islink(os.path.join(current, name))]
        for filename in filenames:
            path = os.path.join(current, filename)
            if os.path.islink(path):
                continue
            try:
                if os.path.commonpath((root, os.path.realpath(path))) != root:
                    continue
            except ValueError:
                continue
            yield path
            seen += 1
            if seen > max_files:
                raise FileSearchError("The file search limit was reached; give a more specific folder.")
            if time.monotonic() - started > budget:
                raise FileSearchError("The search time limit was reached; give a more specific folder.")


def count_files(root):
    count = 0
    for _ in _walk_files(root):
        count += 1
        if count > 20000:
            raise FileSearchError("There are more than 20,000 files; I stopped before the count became unreliable.")
    return count


def find_recent_file(root):
    """Return the newest regular file without following links or executable shortcuts."""
    newest = None
    newest_mtime = -1
    for path in _walk_files(root):
        try:
            modified = os.path.getmtime(path)
        except OSError:
            continue
        if modified > newest_mtime:
            newest, newest_mtime = path, modified
    if newest is None:
        raise FileNotFoundError("I couldn't find any files in that folder.")
    return newest


def _normalize(value):
    return re.sub(r"[\W_]+", " ", value.casefold()).strip()


def find_desktop_file(query, desktop_root):
    """Find one named file within Desktop; reject ambiguous or incomplete searches."""
    root = os.path.realpath(desktop_root)
    if not os.path.isdir(root):
        raise FileNotFoundError("I couldn't find the Desktop folder.")
    query = _normalize(query)
    if not query:
        raise FileNotFoundError("Say the name of the Desktop file to summarize.")

    files = list(_walk_files(root))
    if len(files) > 20000:
        raise FileSearchError("The Desktop search limit was reached; give a more specific file name.")

    exact = [path for path in files if _normalize(os.path.basename(path)) == query
             or _normalize(os.path.splitext(os.path.basename(path))[0]) == query]
    if exact:
        if len(exact) > 1:
            raise AmbiguousFileError(exact[:5])
        return exact[0]

    ranked = []
    for path in files:
        basename = os.path.basename(path)
        stem = os.path.splitext(basename)[0]
        normalized_names = (_normalize(basename), _normalize(stem))
        score = max(difflib.SequenceMatcher(None, query, name).ratio() for name in normalized_names)
        if all(word in _normalize(stem) for word in query.split()):
            score = max(score, 0.88)
        ranked.append((score, path))
    ranked.sort(key=lambda result: result[0], reverse=True)
    if not ranked or ranked[0][0] < 0.62:
        raise FileNotFoundError(f"I couldn't find '{query}' on the Desktop.")
    if len(ranked) > 1 and ranked[1][0] >= ranked[0][0] - 0.04:
        raise AmbiguousFileError([path for _, path in ranked[:5]])
    return ranked[0][1]


def _cap_text(text):
    text = text.strip()
    return text[:MAX_TEXT_CHARS], len(text) > MAX_TEXT_CHARS


def _read_text_file(path):
    with open(path, "rb") as source:
        content = source.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise ValueError("The file is larger than Jarvis's 30 MB reading limit.")
    if b"\x00" in content[:4096]:
        raise ValueError("This doesn't look like a readable text file.")
    for encoding in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("Jarvis couldn't decode this text file.")
    if os.path.splitext(path)[1].casefold() == ".rtf":
        text = re.sub(r"\\'[0-9a-fA-F]{2}|\\[a-zA-Z]+-?\d* ?|[{}]", " ", text)
    return _cap_text(text)


def _open_office_archive(path):
    archive = zipfile.ZipFile(path)
    total_size = sum(info.file_size for info in archive.infolist())
    if total_size > MAX_ARCHIVE_BYTES:
        archive.close()
        raise ValueError("The document expands beyond Jarvis's safe 40 MB reading limit.")
    return archive


def _xml_root(archive, member):
    info = archive.getinfo(member)
    if info.file_size > MAX_ARCHIVE_BYTES:
        raise ValueError("A document section is larger than Jarvis's safe reading limit.")
    with archive.open(info) as source:
        data = source.read(MAX_ARCHIVE_BYTES + 1)
    return ElementTree.fromstring(data)


def _extract_docx(path):
    with _open_office_archive(path) as archive:
        root = _xml_root(archive, "word/document.xml")
    paragraphs = []
    for paragraph in root.iter("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"):
        text = "".join(paragraph.itertext()).strip()
        if text:
            paragraphs.append(text)
    return _cap_text("\n".join(paragraphs))


def _extract_pptx(path):
    with _open_office_archive(path) as archive:
        slides = [name for name in archive.namelist()
                  if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)]
        slides.sort(key=lambda name: int(re.search(r"slide(\d+)", name).group(1)))
        output = []
        for index, name in enumerate(slides, 1):
            root = _xml_root(archive, name)
            text = " ".join(
                node.text or "" for node in root.iter()
                if node.tag.endswith("}t") and node.text
            )
            if text.strip():
                output.append(f"Slide {index}: {text.strip()}")
            if sum(map(len, output)) >= MAX_TEXT_CHARS:
                break
    return _cap_text("\n".join(output))


def _extract_xlsx(path):
    with _open_office_archive(path) as archive:
        shared_strings = []
        if "xl/sharedStrings.xml" in archive.namelist():
            strings_root = _xml_root(archive, "xl/sharedStrings.xml")
            shared_strings = [
                "".join(node.itertext()) for node in strings_root
            ]
        worksheets = [name for name in archive.namelist()
                      if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name)]
        worksheets.sort(key=lambda name: int(re.search(r"sheet(\d+)", name).group(1)))
        output = []
        for index, name in enumerate(worksheets, 1):
            root = _xml_root(archive, name)
            rows = []
            for row in root.iter():
                if not row.tag.endswith("}row"):
                    continue
                cells = []
                for cell in row:
                    if not cell.tag.endswith("}c"):
                        continue
                    value = next((child.text for child in cell if child.tag.endswith("}v")), None)
                    inline = next((child for child in cell if child.tag.endswith("}is")), None)
                    if inline is not None:
                        value = "".join(inline.itertext())
                    elif value is not None and cell.attrib.get("t") == "s":
                        try:
                            value = shared_strings[int(value)]
                        except (ValueError, IndexError):
                            value = ""
                    if value:
                        cells.append(f"{cell.attrib.get('r', '')}={value}")
                if cells:
                    rows.append(" | ".join(cells))
            if rows:
                output.append(f"Sheet {index}:\n" + "\n".join(rows))
            if sum(map(len, output)) >= MAX_TEXT_CHARS:
                break
    return _cap_text("\n\n".join(output))


def _extract_open_document(path):
    with _open_office_archive(path) as archive:
        root = _xml_root(archive, "content.xml")
    return _cap_text(" ".join(root.itertext()))


def _extract_pdf(path):
    try:
        from pypdf import PdfReader
    except ImportError as error:
        raise RuntimeError("PDF reading needs pypdf. Install it with: pip install pypdf") from error
    if os.path.getsize(path) > MAX_FILE_BYTES:
        raise ValueError("The file is larger than Jarvis's 30 MB reading limit.")
    reader = PdfReader(path)
    if reader.is_encrypted:
        raise ValueError("This PDF is password-protected and can't be read.")
    pages = []
    for index, page in enumerate(reader.pages):
        if index >= 150:
            break
        pages.append(f"Page {index + 1}: {page.extract_text() or ''}")
        if sum(map(len, pages)) >= MAX_TEXT_CHARS:
            break
    if len(reader.pages) > 150:
        pages.append("[Only the first 150 pages were read.]")
    return _cap_text("\n\n".join(pages))


def extract_file_text(path):
    """Extract text from supported documents without executing their contents."""
    extension = os.path.splitext(path)[1].casefold()
    if extension == ".pdf":
        return _extract_pdf(path)
    if extension == ".docx":
        return _extract_docx(path)
    if extension == ".pptx":
        return _extract_pptx(path)
    if extension == ".xlsx":
        return _extract_xlsx(path)
    if extension in {".odt", ".odp", ".ods"}:
        return _extract_open_document(path)
    if extension in SUPPORTED_TEXT:
        return _read_text_file(path)
    raise ValueError(
        "That file type isn't supported. Jarvis can summarize PDF, Word, spreadsheet, presentation, "
        "OpenDocument, text/code, CSV/JSON, and common image files."
    )


def image_to_base64(path):
    """Load a Desktop image safely and encode a resized PNG for the vision model."""
    from PySide6.QtCore import QByteArray, QBuffer, QIODevice, Qt
    from PySide6.QtGui import QImageReader

    if os.path.getsize(path) > MAX_FILE_BYTES:
        raise ValueError("The image is larger than Jarvis's 30 MB reading limit.")
    reader = QImageReader(path)
    size = reader.size()
    if size.isValid() and size.width() * size.height() > MAX_IMAGE_PIXELS:
        raise ValueError("This image is too large to process safely.")
    image = reader.read()
    if image.isNull():
        raise ValueError("Jarvis couldn't decode this image.")
    if max(image.width(), image.height()) > 1568:
        image = image.scaled(1568, 1568, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    output = QByteArray()
    buffer = QBuffer(output)
    if not buffer.open(QIODevice.WriteOnly) or not image.save(buffer, "PNG"):
        buffer.close()
        raise RuntimeError("Jarvis couldn't encode this image for analysis.")
    buffer.close()
    return base64.b64encode(bytes(output)).decode("ascii")
