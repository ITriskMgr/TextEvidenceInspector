"""On-demand Google Docs import (the only network feature; never used implicitly).

Flow: the reviewer opens a .gdoc shortcut or pastes a Docs URL and confirms.
The app runs the OAuth 2.0 installed-application flow with PKCE and a
loopback redirect on 127.0.0.1, requesting read-only Drive access, then asks the
Drive API to export the document as .docx. The export is analyzed exactly like
a Word file; Drive file metadata and revision history are added as structure
items. The access token stays in memory for the session and is never written
to disk, logs or reports.

Configuration: a Google Cloud "Desktop app" OAuth client JSON file, imported in
Research Settings (stored at <config dir>/google_oauth_client.json) or named by
the TEI_GOOGLE_CLIENT_FILE environment variable. See docs/GOOGLE_DOCS_SETUP.md.
"""
from __future__ import annotations

import base64
import hashlib
import http.server
import io
import json
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple

from ..resources import config_dir
from . import DocumentError, Extraction, StructureItem

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
DRIVE = "https://www.googleapis.com/drive/v3/files"
SCOPE = "https://www.googleapis.com/auth/drive.readonly"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
GOOGLE_DOC_MIME = "application/vnd.google-apps.document"
CLIENT_FILE_NAME = "google_oauth_client.json"
TIMEOUT = 30
MAX_EXPORT = 10 * 1024 * 1024

_URL_ID = re.compile(r"docs\.google\.com/document/(?:u/\d+/)?d/([A-Za-z0-9_-]{10,})")
_BARE_ID = re.compile(r"^[A-Za-z0-9_-]{20,}$")
_RESOURCE_KEY = re.compile(r"[?&]resourcekey=([A-Za-z0-9_-]+)")


@dataclass(frozen=True)
class DocRef:
    doc_id: str
    resource_key: Optional[str] = None


def parse_reference(value: str) -> DocRef:
    value = (value or "").strip()
    m = _URL_ID.search(value)
    if m:
        k = _RESOURCE_KEY.search(value)
        return DocRef(m.group(1), k.group(1) if k else None)
    if _BARE_ID.match(value):
        return DocRef(value)
    raise DocumentError("gdoc.bad_reference")


def read_shortcut(path) -> DocRef:
    """Read a Drive for desktop .gdoc shortcut (JSON with doc_id / resource_key)."""
    try:
        with open(path, "rb") as f:
            data = json.loads(f.read(65536).decode("utf-8"))
    except (OSError, ValueError):
        raise DocumentError("gdoc.bad_shortcut") from None
    doc_id = data.get("doc_id") or ""
    if not doc_id and data.get("url"):
        return parse_reference(data["url"])
    if not _BARE_ID.match(doc_id) and not re.match(r"^[A-Za-z0-9_-]{10,}$", doc_id):
        raise DocumentError("gdoc.bad_shortcut")
    return DocRef(doc_id, data.get("resource_key") or None)


# ---------------------------------------------------------------- client configuration

def client_file() -> Path:
    env = os.environ.get("TEI_GOOGLE_CLIENT_FILE")
    return Path(env) if env else config_dir() / CLIENT_FILE_NAME


def load_client() -> Tuple[str, str]:
    path = client_file()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise DocumentError("gdoc.no_client") from None
    except (OSError, ValueError):
        raise DocumentError("gdoc.bad_client") from None
    section = data.get("installed") or data.get("web") or data
    cid, secret = section.get("client_id"), section.get("client_secret", "")
    if not cid:
        raise DocumentError("gdoc.bad_client")
    return cid, secret


def import_client_file(source) -> Path:
    data = json.loads(Path(source).read_text(encoding="utf-8"))
    section = data.get("installed") or {}
    if not section.get("client_id"):
        raise DocumentError("gdoc.bad_client")
    target = config_dir() / CLIENT_FILE_NAME
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps({"installed": {k: section[k] for k in
                                             ("client_id", "client_secret", "auth_uri", "token_uri")
                                             if k in section}}), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, target)
    return target


def is_configured() -> bool:
    try:
        load_client()
        return True
    except DocumentError:
        return False


# ---------------------------------------------------------------- OAuth (PKCE, loopback)

def pkce_pair() -> Tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def authorization_url(client_id: str, redirect: str, challenge: str, state: str) -> str:
    return AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code", "scope": SCOPE,
        "code_challenge": challenge, "code_challenge_method": "S256", "state": state,
        "access_type": "online", "prompt": "select_account"})


class _Session:
    token: Optional[str] = None
    expires: float = 0.0


SESSION = _Session()


def forget_token() -> None:
    SESSION.token = None
    SESSION.expires = 0.0


def _authorize(open_browser: Callable[[str], object], cancel: Callable[[], bool],
               wait_seconds: int = 300) -> str:
    if SESSION.token and time.time() < SESSION.expires - 60:
        return SESSION.token
    client_id, client_secret = load_client()
    verifier, challenge = pkce_pair()
    state = secrets.token_urlsafe(24)
    result: Dict[str, str] = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if query.get("state", [""])[0] == state:
                result["code"] = query.get("code", [""])[0]
                result["error"] = query.get("error", [""])[0]
            body = ("<html><body style='font-family:sans-serif'><p>Text Evidence Inspector: "
                    "you can close this tab. / Vous pouvez fermer cet onglet.</p></body></html>")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body.encode("utf-8"))

        def log_message(self, *args):  # keep codes out of logs
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    server.timeout = 0.5
    redirect = f"http://127.0.0.1:{server.server_port}"
    try:
        open_browser(authorization_url(client_id, redirect, challenge, state))
        deadline = time.time() + wait_seconds
        while "code" not in result and time.time() < deadline:
            if cancel():
                raise DocumentError("gdoc.cancelled")
            server.handle_request()
    finally:
        server.server_close()
    if result.get("error") or not result.get("code"):
        raise DocumentError("gdoc.auth_failed", reason=result.get("error") or "timeout")
    payload = urllib.parse.urlencode({
        "code": result["code"], "client_id": client_id, "client_secret": client_secret,
        "redirect_uri": redirect, "grant_type": "authorization_code",
        "code_verifier": verifier}).encode()
    data = _request(urllib.request.Request(TOKEN_URL, data=payload, method="POST"))
    token = json.loads(data.decode("utf-8"))
    SESSION.token = token["access_token"]
    SESSION.expires = time.time() + int(token.get("expires_in", 3600))
    return SESSION.token


def _request(req: urllib.request.Request, limit: int = MAX_EXPORT) -> bytes:
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            data = resp.read(limit + 1)
    except urllib.error.HTTPError as exc:
        code = exc.code
        if code in (401, 403):
            forget_token()
            raise DocumentError("gdoc.forbidden", status=code) from None
        if code == 404:
            raise DocumentError("gdoc.not_found") from None
        raise DocumentError("gdoc.http_error", status=code) from None
    except (urllib.error.URLError, OSError) as exc:
        raise DocumentError("gdoc.network", reason=type(exc).__name__) from None
    if len(data) > limit:
        raise DocumentError("gdoc.too_large")
    return data


def _get(url: str, token: str, ref: DocRef, limit: int = MAX_EXPORT) -> bytes:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    if ref.resource_key:
        req.add_header("X-Goog-Drive-Resource-Keys", f"{ref.doc_id}/{ref.resource_key}")
    return _request(req, limit)


@dataclass(frozen=True)
class ImportedDoc:
    name: str
    docx: bytes
    extraction: Extraction


def import_document(ref: DocRef, open_browser: Callable[[str], object],
                    cancel: Callable[[], bool] = lambda: False) -> ImportedDoc:
    from .ooxml import extract_docx
    token = _authorize(open_browser, cancel)
    fid = urllib.parse.quote(ref.doc_id)
    meta = json.loads(_get(f"{DRIVE}/{fid}?supportsAllDrives=true&fields="
                           "name,mimeType,createdTime,modifiedTime,version,"
                           "owners(displayName),lastModifyingUser(displayName)",
                           token, ref, 1_000_000))
    if meta.get("mimeType") != GOOGLE_DOC_MIME:
        raise DocumentError("gdoc.not_a_document")
    if cancel():
        raise DocumentError("gdoc.cancelled")
    docx = _get(f"{DRIVE}/{fid}/export?mimeType={urllib.parse.quote(DOCX_MIME)}", token, ref)
    revisions = []
    try:
        rev = json.loads(_get(f"{DRIVE}/{fid}/revisions?pageSize=200&fields="
                              "revisions(id,modifiedTime,lastModifyingUser(displayName))",
                              token, ref, 2_000_000))
        revisions = rev.get("revisions", [])
    except DocumentError:
        revisions = []
    ex = extract_docx(io.BytesIO(docx))
    editors = sorted({(r.get("lastModifyingUser") or {}).get("displayName", "") for r in revisions} - {""})
    items = list(ex.items)
    items.append(StructureItem(
        "doc.drive_revisions", len(revisions),
        details={"revision_count": len(revisions), "distinct_editors": len(editors),
                 "drive_version": meta.get("version")},
        personal={"editors": editors, "created": meta.get("createdTime"),
                  "modified": meta.get("modifiedTime"),
                  "owners": [o.get("displayName") for o in meta.get("owners", [])],
                  "revision_times": [r.get("modifiedTime") for r in revisions]},
        refs=(52,)))
    ex = Extraction("gdoc", "gdoc-docx-export-1+" + ex.extractor, ex.text, ex.parts, tuple(items),
                    ex.metadata, ex.limitations + ("google_export_not_original",))
    return ImportedDoc(meta.get("name") or ref.doc_id, docx, ex)
