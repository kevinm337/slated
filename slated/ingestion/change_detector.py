"""Change detector: skip pages that have not changed since they were last processed."""

import hashlib

from .. import config
from ..text import normalize


def fingerprint(page, model):
    content = "\0".join([config.PIPELINE_VERSION, model, normalize(page.text),
                         normalize(page.unverified), *page.hidden])
    return hashlib.sha256(content.encode()).hexdigest()


def is_unchanged(conn, url, print_):
    row = conn.execute("SELECT fingerprint FROM page_state WHERE url = ?", (url,)).fetchone()
    return row is not None and row["fingerprint"] == print_


def remember(conn, url, print_):
    with conn:
        conn.execute("INSERT INTO page_state (url, fingerprint) VALUES (?, ?)"
                     " ON CONFLICT(url) DO UPDATE SET fingerprint = excluded.fingerprint",
                     (url, print_))
