"""Download the silver-layer SQLite database from its public Google Drive share.

The 110 MB database is gitignored. Google Drive serves files this large behind
a "virus scan warning" interstitial, so a plain GET returns HTML; this module
follows the interstitial's confirm form, streams to a temporary file, verifies
the SQLite header (and the published SHA-256), then moves it into place.
"""
from __future__ import annotations

import hashlib
import html
import logging
import re
import tempfile
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

from ..config import DEFAULT_DB_DRIVE_ID, DEFAULT_DB_SHA256, Settings, get_settings

log = logging.getLogger(__name__)

_DRIVE_URL = "https://drive.google.com/uc?export=download&id={id}"
_SQLITE_MAGIC = b"SQLite format 3\x00"


class FetchError(RuntimeError):
    pass


def _confirm_url(page: str) -> str | None:
    form = re.search(r'<form[^>]+id="download-form"[^>]+action="([^"]+)"', page)
    if not form:
        return None
    fields = dict(re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)"', page))
    return html.unescape(form.group(1)) + "?" + urllib.parse.urlencode(fields)


def fetch_db(
    settings: Settings | None = None,
    *,
    file_id: str = DEFAULT_DB_DRIVE_ID,
    expected_sha256: str | None = DEFAULT_DB_SHA256,
    force: bool = False,
) -> Path:
    settings = settings or get_settings()
    dest = settings.sqlite_path
    if dest.exists() and not force:
        log.info("Database already present at %s (use --force to re-download)", dest)
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)

    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
    opener.addheaders = [("User-Agent", "disaster-intel-fetch/2.0")]
    url = _DRIVE_URL.format(id=urllib.parse.quote(file_id))
    resp = opener.open(url, timeout=60)
    if "text/html" in resp.headers.get("Content-Type", ""):
        confirm = _confirm_url(resp.read().decode("utf-8", "replace"))
        if not confirm:
            raise FetchError("Google Drive returned an HTML page without a download form (is the file shared?)")
        resp = opener.open(confirm, timeout=60)

    digest = hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False, suffix=".part") as tmp:
        tmp_path = Path(tmp.name)
        first = True
        while chunk := resp.read(1 << 20):
            if first and not chunk.startswith(_SQLITE_MAGIC):
                tmp_path.unlink(missing_ok=True)
                raise FetchError("Downloaded file is not a SQLite database")
            first = False
            digest.update(chunk)
            tmp.write(chunk)
    if expected_sha256 and digest.hexdigest() != expected_sha256:
        tmp_path.unlink(missing_ok=True)
        raise FetchError(f"Checksum mismatch: got {digest.hexdigest()}, expected {expected_sha256}")
    tmp_path.replace(dest)
    log.info("Saved %s (%.1f MB)", dest, dest.stat().st_size / 1e6)
    return dest
