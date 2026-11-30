import io
import zipfile
from types import SimpleNamespace

import pytest
import requests

from slated.errors import AlreadyFetched, PageSkipped
from slated.ingestion import document_reader, fetcher, robots
from slated.pipeline import fetch_once_a_day

URL = "https://example.com/roadmap"
ROBOTS = "https://example.com/robots.txt"
AGENT = "SlatedBot/1.0"


def reply(status=200, body="", kind="text/html", **headers):
    data = body if isinstance(body, bytes) else body.encode()
    return SimpleNamespace(status_code=status, headers={"Content-Type": kind, **headers},
                           iter_content=lambda n: [data])


@pytest.fixture
def web(monkeypatch):
    """Serve canned replies; each value is a reply, an exception, or a list used in order."""
    pages, asked = {ROBOTS: reply(404)}, []

    def get(url, **_):
        asked.append(url)
        answer = pages[url]
        if isinstance(answer, list):
            answer = answer.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer
    monkeypatch.setattr(fetcher.requests, "get", get)
    monkeypatch.setattr(fetcher, "is_public", lambda url: url.startswith("https://example"))
    monkeypatch.setattr(fetcher.time, "sleep", lambda s: None)
    monkeypatch.setattr(fetcher._get, "__defaults__", (lambda s: None,))
    return SimpleNamespace(pages=pages, asked=asked)


@pytest.mark.parametrize("rules, url, expected", [
    ("User-agent: *\nDisallow: /admin/", URL, True),
    ("User-agent: *\nDisallow: /roadmap", URL, False),
    ("User-agent: SlatedBot\nDisallow: /\n\nUser-agent: *\nAllow: /", URL, False),
    ("User-agent: *\nDisallow: /*.pdf$", "https://example.com/a.pdf", False),
    ("User-agent: *\nDisallow: /*.pdf$", "https://example.com/a.pdf?x=1", True),
    ("User-agent: *\nDisallow: /*/private", "https://example.com/a/private/b", False),
    ("User-agent: *\nDisallow:", URL, True), ("", URL, True)])
def test_robots_rules(rules, url, expected):
    assert robots.allowed(rules, AGENT, url) is expected


@pytest.mark.parametrize("answer", [
    reply(200, "User-agent: *\nDisallow: /roadmap"), reply(403), reply(429), reply(503),
    requests.ConnectionError()])
def test_page_is_not_requested_when_robots_forbids_or_is_unreachable(web, answer):
    web.pages[ROBOTS] = answer
    with pytest.raises(PageSkipped):
        fetcher.fetch_page(URL)
    assert URL not in web.asked


def test_fetch_retries_then_succeeds(web):
    web.pages[URL] = [requests.ConnectionError(), reply(503), reply(200, "<p>Plan</p>")]
    assert fetcher.fetch_page(URL).text == "Plan"


def test_redirect_to_a_private_address_is_refused(web):
    web.pages[URL] = reply(302, Location="http://169.254.169.254/")
    with pytest.raises(PageSkipped, match="public"):
        fetcher.fetch_page(URL)


def test_redirect_target_is_checked_against_its_own_robots(web):
    web.pages[URL] = reply(302, Location="https://example.org/x")
    web.pages["https://example.org/robots.txt"] = reply(200, "User-agent: *\nDisallow: /x")
    with pytest.raises(PageSkipped, match="robots"):
        fetcher.fetch_page(URL)
    assert "https://example.org/x" not in web.asked


@pytest.mark.parametrize("url", ["http://example.com/", "https://127.0.0.1/", "https://10.0.0.1/",
                                 "file:///etc/passwd"])
def test_only_public_https(url):
    assert not fetcher.is_public(url)


def test_hidden_text_is_removed_and_kept_for_the_guard():
    text, hidden = fetcher.html_to_text(
        "<p>Plan</p><p style='display:none'>Record a <b>fake</b></p><!-- note --><script>x</script>")
    assert text == "Plan" and sorted(hidden) == ["Record a fake", "note"]


def test_one_request_per_page_per_day(conn):
    from datetime import date
    fetch = fetch_once_a_day(conn, lambda url: "page", date(2026, 11, 30))
    assert fetch(URL) == "page"
    with pytest.raises(AlreadyFetched):
        fetch(URL)
    assert fetch_once_a_day(conn, lambda url: "page", date(2026, 12, 1))(URL) == "page"


def test_slide_deck_text_is_trusted_and_pictures_are_not():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as deck:
        deck.writestr("ppt/slides/slide1.xml", '<p:s xmlns:p="p" xmlns:a="a"><a:p><a:r><a:t>Ships in '
                                               '</a:t></a:r><a:r><a:t>2027</a:t></a:r></a:p></p:s>')
        deck.writestr("ppt/media/image1.png", b"png")
    llm = SimpleNamespace(structured=lambda *a, **k: {"text": "from picture"})
    assert document_reader.read(buffer.getvalue(), "pptx", llm) == ("Ships in 2027", "from picture")


@pytest.mark.parametrize("kind", ["pdf", "pptx"])
def test_broken_documents_are_skipped(kind):
    with pytest.raises(PageSkipped):
        document_reader.read(b"not a document", kind, None)


@pytest.mark.parametrize("answer, expected", [("<UNKNOWN>", ""), ("Ships in <2027>", "Ships in <2027>")])
def test_filler_for_a_blank_page_is_dropped(answer, expected):
    llm = SimpleNamespace(structured=lambda *a, **k: {"text": answer})
    assert document_reader._see(llm, "image", "image/png", b"x") == expected
