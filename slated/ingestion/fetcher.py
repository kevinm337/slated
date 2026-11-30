"""Fetcher: download one page politely and turn it into text."""

import ipaddress
import re
import socket
import time
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup, Comment

from .. import config
from ..errors import PageSkipped
from . import robots

TIMEOUT, TRIES, MAX_BYTES, MAX_REDIRECTS = 30, 3, 15_000_000, 5
_HIDDEN = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0(?![.\d])"
                     r"|opacity\s*:\s*0(?![.\d])", re.I)


@dataclass
class Page:
    url: str
    text: str
    hidden: list = field(default_factory=list)      # hidden text, removed from the page
    unverified: str = ""                            # text only a model has read


def is_public(url):
    """True for https URLs whose host resolves only to public addresses."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        return False
    try:
        infos = socket.getaddrinfo(parts.hostname, 443)
    except OSError:
        return False
    return all(ipaddress.ip_address(info[4][0]).is_global for info in infos)


def _get(url, sleep=time.sleep):
    """One GET without redirects, retried on network errors, 429 and 5xx."""
    for attempt in range(1, TRIES + 1):
        wait = 2 ** attempt
        try:
            response = requests.get(url, headers={"User-Agent": config.USER_AGENT},
                                    timeout=TIMEOUT, allow_redirects=False, stream=True)
            if response.status_code != 429 and response.status_code < 500:
                return response
            retry_after = response.headers.get("Retry-After", "")
            wait = min(int(retry_after), 60) if retry_after.isdigit() else wait
            problem = f"HTTP {response.status_code}"
        except requests.RequestException as error:
            problem = type(error).__name__
        if attempt < TRIES:
            sleep(wait)
    raise PageSkipped(f"{url} unreachable after {TRIES} tries ({problem})")


def _body(response):
    data = bytearray()
    for chunk in response.iter_content(65536):
        data += chunk
        if len(data) > MAX_BYTES:
            raise PageSkipped(f"page is larger than {MAX_BYTES} bytes")
    return bytes(data)


def _follow(url, before_each):
    for _ in range(MAX_REDIRECTS + 1):
        if not is_public(url):
            raise PageSkipped(f"{url} is not a public https address")
        before_each(url)
        response = _get(url)
        if response.status_code not in (301, 302, 303, 307, 308):
            return url, response
        url = urljoin(url, response.headers.get("Location", ""))
    raise PageSkipped("too many redirects")


def check_robots(url):
    """Raise PageSkipped unless the site's robots.txt allows this URL."""
    parts = urlsplit(url)
    _, response = _follow(f"{parts.scheme}://{parts.netloc}/robots.txt", lambda _: None)
    if response.status_code in (401, 403):
        raise PageSkipped(f"robots.txt access refused (HTTP {response.status_code})")
    if response.status_code >= 400:
        return  # the site publishes no robots.txt, so nothing is disallowed
    if not robots.allowed(_body(response).decode("utf-8", "replace"), config.USER_AGENT, url):
        raise PageSkipped("disallowed by robots.txt")


def html_to_text(html):
    """Return (visible text, hidden passages). Hidden text never reaches the extractor."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "template"]):
        tag.decompose()
    hidden = [str(c).strip() for c in soup.find_all(string=lambda s: isinstance(s, Comment))]
    for tag in soup.find_all(lambda t: t.has_attr("hidden") or _HIDDEN.search(t.get("style", ""))):
        if tag.decomposed:
            continue
        hidden.append(tag.get_text(" ", strip=True))
        tag.decompose()
    return soup.get_text("\n", strip=True), [h for h in hidden if h]


def fetch_page(url, read_document=None):
    """Return a Page, or raise PageSkipped. read_document(bytes, kind) handles files."""
    final, response = _follow(url, check_robots)
    if response.status_code >= 400:
        raise PageSkipped(f"HTTP {response.status_code}")
    kind = response.headers.get("Content-Type", "").split(";")[0].strip().lower()
    body = _body(response)
    if "html" in kind:
        text, hidden = html_to_text(body)
        page = Page(url, text, hidden)
    elif read_document and (kind == "application/pdf" or "presentationml" in kind):
        text, unverified = read_document(body, "pdf" if kind == "application/pdf" else "pptx")
        page = Page(url, text, unverified=unverified)
    else:
        raise PageSkipped(f"cannot read content type {kind or 'unknown'}")
    if not (page.text or page.unverified):
        raise PageSkipped("page has no readable text")
    return page
