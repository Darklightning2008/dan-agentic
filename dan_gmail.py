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


def desktop_client_path():
    """Optional deployment-supplied Google Desktop OAuth registration."""
    path = os.environ.get("DAN_GMAIL_CLIENT_JSON", "").strip()
    return path if path and os.path.isfile(path) else None


def can_sign_in_directly():
    if desktop_client_path():
        return True
    _, Credentials, _, _ = _libraries()
    with _LOCK:
        saved = _read_saved_credentials(Credentials)
    return bool(saved and saved.client_id and saved.client_secret)


def configure_account(client_secrets_path=None):
    """Open Google's browser sign-in with the configured or previously used client."""
    _, Credentials, InstalledAppFlow, build = _libraries()
    path = client_secrets_path or desktop_client_path()
    if path:
        if not os.path.isfile(path):
            raise FileNotFoundError("The selected Google OAuth client JSON file does not exist.")
        flow = InstalledAppFlow.from_client_secrets_file(path, SCOPES, autogenerate_code_verifier=True)
    else:
        with _LOCK:
            saved = _read_saved_credentials(Credentials)
        if not saved or not saved.client_id or not saved.client_secret:
            raise RuntimeError("DAN needs a registered Google Desktop OAuth client before sign-in can open.")
        flow = InstalledAppFlow.from_client_config({"installed": {
            "client_id": saved.client_id, "client_secret": saved.client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": ["http://localhost"],
        }}, SCOPES, autogenerate_code_verifier=True)
    credentials = flow.run_local_server(port=0, prompt="select_account consent", access_type="offline",
                                       timeout_seconds=180)
    service = build("gmail", "v1", credentials=credentials, cache_discovery=False)
    address = service.users().getProfile(userId="me").execute()["emailAddress"]
    with _LOCK:
        _save_credentials(credentials)
    return address


def _credentials():
    Request, Credentials, _, _ = _libraries()
    with _LOCK:
        credentials = _read_saved_credentials(Credentials)
        if credentials is None:
            raise RuntimeError("Gmail isn't connected yet. Open the DAN dashboard, then Tools → Gmail settings.")
        if not credentials.has_scopes(SCOPES):
            raise RuntimeError("Gmail permissions changed. Set up Gmail again to approve the requested permissions.")
        if credentials.expired and credentials.refresh_token:
            from google.auth.exceptions import RefreshError
            try:
                credentials.refresh(Request())
            except RefreshError as error:
                if "invalid_grant" in str(error):
                    raise RuntimeError("Gmail authorization expired or was revoked. Reconnect via Dashboard → Tools → Gmail settings.") from None
                raise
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


def list_inbox(limit=50, *, brief=False):
    """Read a bounded recent inbox window and label conversations not answered by the account."""
    limit = max(1, min(int(limit), 100))
    service = _service()
    profile = service.users().getProfile(userId="me").execute()
    account = str(profile.get("emailAddress", "")).casefold()
    query = ("in:inbox newer_than:14d -category:promotions -category:social -category:forums"
             if brief else "in:inbox newer_than:90d")
    listing = service.users().messages().list(userId="me", q=query, maxResults=limit).execute()
    messages = []
    for item in listing.get("messages") or []:
        raw = service.users().messages().get(userId="me", id=item["id"], format="full").execute()
        headers = _headers(raw)
        sender = email.utils.parseaddr(headers.get("from", ""))[1].casefold()
        bulk = bool(headers.get("list-unsubscribe") or headers.get("list-id")
                    or headers.get("precedence", "").strip().casefold() in {"list", "bulk"})
        if brief and (bulk or account and sender == account):
            continue
        messages.append({
            "id": str(item["id"]), "thread_id": str(raw.get("threadId", item.get("threadId", ""))),
            "from": headers.get("from", "Unknown sender")[:300],
            "to": headers.get("to", "")[:500], "cc": headers.get("cc", "")[:500],
            "subject": headers.get("subject", "(no subject)")[:300],
            "date": headers.get("date", "")[:120], "body": _body_from_payload(raw.get("payload") or {}),
            "snippet": str(raw.get("snippet", ""))[:500],
            "unread": "UNREAD" in (raw.get("labelIds") or []),
            "labels": list(raw.get("labelIds") or []), "mock": False, "bulk_mail": bulk,
            "is_from_account": bool(account and sender == account),
            "auto_submitted": headers.get("auto-submitted", ""),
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
        if account and last_address:
            threads[thread_id] = last_address.casefold() != account
    for item in messages:
        needs_reply = threads.get(item["thread_id"])
        item["unanswered"] = needs_reply is True
        item["thread_answered"] = needs_reply is False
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


def verify_sent_message(message_id):
    message = _service().users().messages().get(
        userId="me", id=message_id, format="minimal"
    ).execute()
    if message.get("id") != message_id or "SENT" not in message.get("labelIds", []):
        raise RuntimeError("Gmail did not confirm the message in Sent.")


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


def find_invoice_threads(address, invoice_id, *, service=None, include_body=False):
    """Require an exact participant and invoice reference, with optional body checks."""
    if not re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", address):
        raise ValueError("Enter the customer's exact email address.")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{1,49}", invoice_id):
        raise ValueError("Enter a 2–50 character invoice reference using letters, digits, dashes or underscores.")
    service = service or _service()
    messages = service.users().messages()
    field = "" if include_body else "subject:"
    query = f'{{from:{address} to:{address}}} {field}"{invoice_id}"'
    candidates = messages.list(userId="me", q=query, maxResults=20).execute()
    reference = re.compile(r"(?<![\w-])" + re.escape(invoice_id) + r"(?![\w-])", re.I)
    matched = {}
    for item in candidates.get("messages", []):
        raw = messages.get(userId="me", id=item["id"], format="metadata",
                           metadataHeaders=["From", "To", "Subject", "Date"]).execute()
        headers = _headers(raw)
        addresses = {value.casefold() for _, value in email.utils.getaddresses(
                     [headers.get("from", ""), headers.get("to", "")])}
        subject = headers.get("subject", "")
        thread = raw.get("threadId")
        if address.casefold() not in addresses or not thread or thread in matched:
            continue
        found = reference.search(subject)
        if not found and include_body:
            full = messages.get(userId="me", id=item["id"], format="full").execute()
            found = reference.search(_body_from_payload(full.get("payload") or {}))
        if found:
            matched[thread] = (thread, subject[:180], headers.get("date", "")[:100])
    return list(matched.values())

def find_quote_request(subject):
    """Find a single inbox message with the exact spoken subject."""
    subject = subject.strip()
    safe_subject = subject.replace('"', " ").replace("\\", " ")
    service = _service()
    messages = service.users().messages()
    listing = messages.list(userId="me", q=f'in:inbox subject:"{safe_subject}"', maxResults=20).execute()
    matches = []
    for item in listing.get("messages") or []:
        raw = messages.get(userId="me", id=item["id"], format="full").execute()
        headers = _headers(raw)
        if headers.get("subject", "").strip().casefold() == subject.casefold():
            matches.append({"id": item["id"], "thread_id": raw.get("threadId"),
                            "subject": headers["subject"], "from": headers.get("from", ""),
                            "body": _body_from_payload(raw.get("payload") or {})})
    if len(matches) != 1 or listing.get("nextPageToken"):
        raise LookupError("No unique exact inbox match.")
    return matches[0]

def list_quote_requests():
    """Return recent quote-subject matches, excluding bulk mail and duplicate threads."""
    messages = _service().users().messages()
    query = ("in:inbox newer_than:14d -category:promotions -category:social "
             "-category:forums {subject:quote subject:quotation subject:rfq}")
    listing = messages.list(userId="me", q=query, maxResults=20).execute(num_retries=1)
    results = []
    seen_threads = set()
    for item in listing.get("messages") or []:
        raw = messages.get(userId="me", id=item["id"], format="full").execute(num_retries=1)
        headers = _headers(raw)
        subject = headers.get("subject", "").strip()
        thread = raw.get("threadId") or item.get("threadId") or item["id"]
        if (thread in seen_threads or headers.get("list-unsubscribe") or headers.get("list-id")
                or headers.get("precedence", "").casefold() in {"bulk", "list"}
                or set(raw.get("labelIds") or []) & {"CATEGORY_PROMOTIONS", "CATEGORY_SOCIAL", "CATEGORY_FORUMS"}
                or not re.search(r"\b(?:quote|quotation|rfq)s?\b", subject, re.I)):
            continue
        seen_threads.add(thread)
        results.append({"id": item["id"], "thread_id": thread, "subject": subject,
                        "from": headers.get("from", "Unknown sender"), "date": headers.get("date", ""),
                        "body": _body_from_payload(raw.get("payload") or {}), "mock": False})
        if len(results) == 5:
            break
    return results


def read_recent_subjects():
    """Read up to five Inbox headers for a user-requested inbox overview."""
    messages = _service().users().messages()
    listing = messages.list(userId="me", q="in:inbox", maxResults=5).execute(num_retries=1)
    results = []
    for entry in listing.get("messages") or []:
        raw = messages.get(userId="me", id=entry["id"], format="metadata",
                           metadataHeaders=["Subject", "From"]).execute(num_retries=1)
        headers = _headers(raw)
        results.append((headers.get("subject", "(no subject)")[:180],
                        headers.get("from", "Unknown sender")[:180]))
    return results

def read_full_email(message_id):
    """Read the selected message's original decoded MIME body without summarizing."""
    import email.policy

    if not isinstance(message_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", message_id):
        raise ValueError("The Gmail message ID is invalid.")
    response = _service().users().messages().get(
        userId="me", id=message_id, format="raw"
    ).execute(num_retries=1)
    encoded = response.get("raw")
    if response.get("id") != message_id or not isinstance(encoded, str) or not encoded:
        raise RuntimeError("Gmail did not return the original content for the selected message.")
    raw = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
    original = email.message_from_bytes(raw, policy=email.policy.default)
    body = original.get_body(preferencelist=("plain", "html"))
    if body is None:
        raise ValueError("This email has no readable text body.")
    payload = body.get_payload(decode=True)
    if not isinstance(payload, bytes):
        raise ValueError("The original message body could not be decoded.")
    try:
        text = payload.decode(body.get_content_charset() or "utf-8")
    except (LookupError, UnicodeError) as error:
        raise ValueError("The original email character encoding could not be read without changing the text.") from error
    return {"subject": str(original.get("Subject") or "(no subject)"),
            "from": str(original.get("From") or "Unknown sender"),
            "body": text, "html": body.get_content_type() == "text/html"}
