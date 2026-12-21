"""Explicitly requested Gmail reads and sends using user-consented OAuth."""

import base64
import datetime
import email.message
import email.utils
import html
import json
import os
import re
import tempfile
import threading

SCOPES = (
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
)
MAX_UNREAD_MESSAGES = 10
MAX_MESSAGE_CHARS = 10000
_LOCK = threading.RLock()
_SUMMARY_LOCK = threading.Lock()


def _token_path():
    if os.name == "nt":
        root = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
        folder = os.path.join(root, "Jarvis")
    else:
        folder = os.path.join(os.path.expanduser("~"), ".jarvis")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "gmail_token.json")


def _read_saved_credentials(Credentials):
    if os.name == "nt":
        from dan_core import read_api_secret

        token = read_api_secret("gmail_oauth_token")
        if token:
            return Credentials.from_authorized_user_info(json.loads(token), SCOPES)
    token_path = _token_path()
    if os.path.isfile(token_path):
        return Credentials.from_authorized_user_file(token_path, SCOPES)
    return None


def _save_credentials(credentials):
    if os.name == "nt":
        from dan_core import store_api_secret

        store_api_secret("gmail_oauth_token", credentials.to_json())
        return
    token_path = _token_path()
    temporary_path = token_path + ".tmp"
    with open(temporary_path, "w", encoding="utf-8") as token_file:
        token_file.write(credentials.to_json())
        token_file.flush()
        os.fsync(token_file.fileno())
    os.chmod(temporary_path, 0o600)
    os.replace(temporary_path, token_path)


def _libraries():
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as error:
        raise RuntimeError(
            "Gmail support needs Google API libraries. Install with: "
            "pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib"
        ) from error
    return Request, Credentials, InstalledAppFlow, build


def configure_account(client_secrets_path):
    """Run Google's desktop OAuth flow and save the user's Gmail token locally."""
    _, _, InstalledAppFlow, build = _libraries()
    if not os.path.isfile(client_secrets_path):
        raise FileNotFoundError("The selected Google OAuth client JSON file does not exist.")
    flow = InstalledAppFlow.from_client_secrets_file(client_secrets_path, SCOPES)
    credentials = flow.run_local_server(port=0, prompt="consent", access_type="offline")
    with _LOCK:
        _save_credentials(credentials)
    service = build("gmail", "v1", credentials=credentials, cache_discovery=False)
    return service.users().getProfile(userId="me").execute()["emailAddress"]


def _credentials():
    Request, Credentials, _, _ = _libraries()
    with _LOCK:
        credentials = _read_saved_credentials(Credentials)
        if credentials is None:
            raise RuntimeError("Gmail isn't connected yet. Right-click DAN and choose Set up Gmail.")
        if not credentials.has_scopes(SCOPES):
            raise RuntimeError("Gmail permissions changed. Set up Gmail again to approve the requested permissions.")
        if credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())
            _save_credentials(credentials)
    return credentials


def _service():
    _, _, _, build = _libraries()
    return build("gmail", "v1", credentials=_credentials(), cache_discovery=False)


def _decode_body(encoded):
    if not encoded:
        return ""
    return base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).decode("utf-8", "replace")


def _body_from_payload(payload):
    plain, html_parts = [], []
    stack = [payload]
    while stack:
        part = stack.pop()
        if part.get("filename"):
            continue
        mime_type = part.get("mimeType", "").lower()
        body = part.get("body") or {}
        if mime_type in {"text/plain", "text/html"} and body.get("data"):
            content = _decode_body(body["data"])
            (plain if mime_type == "text/plain" else html_parts).append(content)
        stack.extend(reversed(part.get("parts") or []))
    text = "\n".join(plain)
    if not text and html_parts:
        text = re.sub(r"(?is)<(script|style)\b.*?>.*?</\1\s*>", " ", "\n".join(html_parts))
        text = re.sub(r"(?s)<[^>]+>", " ", text)
        text = html.unescape(text)
    return " ".join(text.split())[:MAX_MESSAGE_CHARS]


def list_unread_inbox(limit=MAX_UNREAD_MESSAGES):
    """Fetch at most `limit` unread inbox messages, without fetching attachments."""
    service = _service()
    listing = service.users().messages().list(
        userId="me", q="in:inbox is:unread", maxResults=max(1, min(int(limit), MAX_UNREAD_MESSAGES))
    ).execute()
    messages = []
    for item in listing.get("messages") or []:
        message = service.users().messages().get(
            userId="me", id=item["id"], format="full"
        ).execute()
        headers = {
            entry.get("name", "").casefold(): entry.get("value", "")
            for entry in (message.get("payload") or {}).get("headers", [])
        }
        messages.append({
            "id": item["id"],
            "from": headers.get("from", "Unknown sender")[:300],
            "subject": headers.get("subject", "(no subject)")[:300],
            "date": headers.get("date", "")[:120],
            "body": _body_from_payload(message.get("payload") or {}),
        })
    return messages


def _headers(raw_message):
    return {entry.get("name", "").casefold(): entry.get("value", "")
            for entry in (raw_message.get("payload") or {}).get("headers", [])}


def list_inbox(limit=50):
    """Read a bounded recent inbox window and label conversations not answered by the account."""
    limit = max(1, min(int(limit), 100))
    service = _service()
    profile = service.users().getProfile(userId="me").execute()
    account = str(profile.get("emailAddress", "")).casefold()
    listing = service.users().messages().list(
        userId="me", q="in:inbox newer_than:90d", maxResults=limit
    ).execute()
    messages = []
    for item in listing.get("messages") or []:
        raw = service.users().messages().get(userId="me", id=item["id"], format="full").execute()
        headers = _headers(raw)
        messages.append({
            "id": str(item["id"]), "thread_id": str(raw.get("threadId", item.get("threadId", ""))),
            "from": headers.get("from", "Unknown sender")[:300],
            "to": headers.get("to", "")[:500], "cc": headers.get("cc", "")[:500],
            "subject": headers.get("subject", "(no subject)")[:300],
            "date": headers.get("date", "")[:120], "body": _body_from_payload(raw.get("payload") or {}),
            "snippet": str(raw.get("snippet", ""))[:500],
            "unread": "UNREAD" in (raw.get("labelIds") or []),
            "labels": list(raw.get("labelIds") or []), "mock": False,
        })

    threads = {}
    for item in messages:
        thread_id = item["thread_id"]
        if not thread_id or thread_id in threads:
            continue
        thread = service.users().threads().get(
            userId="me", id=thread_id, format="metadata", metadataHeaders=["From"]
        ).execute()
        thread_messages = thread.get("messages") or []
        last_headers = _headers(thread_messages[-1]) if thread_messages else {}
        _, last_address = email.utils.parseaddr(last_headers.get("from", ""))
        threads[thread_id] = bool(account and last_address.casefold() != account)
    for item in messages:
        item["unanswered"] = threads.get(item["thread_id"], False)
    return messages


def get_thread(thread_id, limit=8):
    """Read a short recent conversation excerpt for contextual reply drafting."""
    safe_id = str(thread_id or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", safe_id):
        raise ValueError("That email conversation ID is invalid.")
    response = _service().users().threads().get(userId="me", id=safe_id, format="full").execute()
    rows = []
    for raw in (response.get("messages") or [])[-max(1, min(int(limit), 12)):]:
        headers = _headers(raw)
        rows.append({"id": raw.get("id", ""), "message_id": headers.get("message-id", "")[:500],
                     "references": headers.get("references", "")[:1000],
                     "from": headers.get("from", "Unknown sender")[:300],
                     "to": headers.get("to", "")[:500], "subject": headers.get("subject", "(no subject)")[:300],
                     "date": headers.get("date", "")[:120], "body": _body_from_payload(raw.get("payload") or {})})
    return rows


def save_summary_file(desktop, messages, summary):
    """Atomically save a formatted email report on the Desktop."""
    root = os.path.realpath(desktop)
    if not os.path.isdir(root):
        raise FileNotFoundError("The Desktop folder isn't available.")
    if not messages or not summary.strip():
        raise ValueError("There are no email summaries to save.")
    generated = datetime.datetime.now().astimezone()
    report = (
        "# Email summary\n\n"
        f"- Generated: {generated.strftime('%A, %d %B %Y at %I:%M %p %Z')}\n"
        f"- Messages summarized: {len(messages)}\n\n"
        "---\n\n"
        + summary.strip()
        + "\n"
    )
    stamp = generated.strftime("%Y%m%d_%H%M%S")
    with _SUMMARY_LOCK:
        suffix = 1
        while True:
            extra = "" if suffix == 1 else f"_{suffix}"
            destination = os.path.join(root, f"DAN_Email_Summary_{stamp}{extra}.md")
            if not os.path.exists(destination):
                break
            suffix += 1
        temporary_path = None
        try:
            descriptor, temporary_path = tempfile.mkstemp(
                prefix=".jarvis-email-summary-", suffix=".tmp", dir=root)
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as output:
                output.write(report)
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary_path, destination)
        except OSError as error:
            if temporary_path and os.path.exists(temporary_path):
                os.remove(temporary_path)
            raise RuntimeError(f"Couldn't save the email summary on your Desktop: {error}") from error
    return destination


def send_message(recipient, subject, body, *, thread_id=None):
    """Send one plain-text email; the caller must get explicit user confirmation first."""
    address = recipient.strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s.]+", address):
        raise ValueError("That email address doesn't look valid.")
    message = email.message.EmailMessage()
    message["To"] = address
    clean_subject = " ".join(subject.split())[:240]
    message["Subject"] = clean_subject
    message.set_content(body[:20000])
    encoded = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
    service = _service()
    request_body = {"raw": encoded}
    if thread_id:
        messages = get_thread(thread_id)
        if messages:
            last_id = messages[-1].get("message_id", "").strip()
            references = " ".join(value for value in
                                  (messages[-1].get("references", "").strip(), last_id) if value)
            if last_id:
                message["In-Reply-To"] = last_id
            if references:
                message["References"] = references[:1500]
            encoded = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
            request_body["raw"] = encoded
        request_body["threadId"] = str(thread_id)
    return service.users().messages().send(
        userId="me", body=request_body
    ).execute()


def disconnect_account():
    if os.name == "nt":
        raise RuntimeError("Remove the legacy Gmail OAuth entry from Windows Credential Manager, then reconnect.")
    token_path = _token_path()
    with _LOCK:
        try:
            os.remove(token_path)
        except FileNotFoundError:
            return False
    return True


def is_configured():
    if os.name == "nt":
        from dan_core import read_api_secret

        return bool(read_api_secret("gmail_oauth_token"))
    return os.path.isfile(_token_path())
