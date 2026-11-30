"""Document reader: PDFs and slide decks.

Text stored in the file is read by code and can be checked against. Pages and pictures
with no stored text are read by the model; that text is kept apart as unverified, and
events quoting it always go to the review queue.
"""

import base64
import io
import posixpath
import re
import zipfile
from xml.etree import ElementTree

from pypdf import PdfReader, PdfWriter
from pypdf.errors import PyPdfError

from ..errors import PageSkipped
from ..llm import tool

TOOL = tool("transcribe", "Return the text exactly as printed.", {"text": {"type": "string"}})
SYSTEM = ("Transcribe all readable text exactly as printed. Add nothing. If there is no readable "
          "text, return an empty string.")
_FILLER = re.compile(r"\s*<[A-Z_ ]+>\s*")  # what a model may return for a blank page
MAX_PICTURES, MAX_UNZIPPED = 20, 100_000_000
_IMAGES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


def _see(llm, kind, media_type, data):
    block = {"type": kind, "source": {"type": "base64", "media_type": media_type,
                                      "data": base64.standard_b64encode(data).decode()}}
    content = [block, {"type": "text", "text": "Transcribe this."}]
    text = llm.structured("document_reader", SYSTEM, content, TOOL)["text"]
    return "" if _FILLER.fullmatch(text) else text


def read_pdf(data, llm):
    try:
        reader = PdfReader(io.BytesIO(data))
        texts = [page.extract_text() or "" for page in reader.pages]
        empty = [i for i, text in enumerate(texts) if not text.strip()][:MAX_PICTURES]
        seen = ""
        if empty:
            writer = PdfWriter()
            for i in empty:
                writer.add_page(reader.pages[i])
            buffer = io.BytesIO()
            writer.write(buffer)
            seen = _see(llm, "document", "application/pdf", buffer.getvalue())
    except PyPdfError as error:
        raise PageSkipped(f"unreadable PDF ({error})") from error
    return "\n".join(t for t in texts if t.strip()), seen


def read_pptx(data, llm):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as deck:
            if sum(info.file_size for info in deck.infolist()) > MAX_UNZIPPED:
                raise PageSkipped("slide deck is too large when unpacked")
            names = deck.namelist()
            slides = [n for n in names if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
            slides.sort(key=lambda n: int("".join(filter(str.isdigit, posixpath.basename(n))) or 0))
            lines = []
            for name in slides:
                for element in ElementTree.fromstring(deck.read(name)).iter():
                    if element.tag.endswith("}p"):
                        runs = [e.text or "" for e in element.iter() if e.tag.endswith("}t")]
                        lines.append("".join(runs))
            pictures = [n for n in names if n.startswith("ppt/media/")
                        and posixpath.splitext(n)[1].lower() in _IMAGES][:MAX_PICTURES]
            seen = [_see(llm, "image", _IMAGES[posixpath.splitext(n)[1].lower()], deck.read(n))
                    for n in pictures]
    except (zipfile.BadZipFile, ElementTree.ParseError) as error:
        raise PageSkipped(f"unreadable slide deck ({error})") from error
    return "\n".join(line for line in lines if line.strip()), "\n".join(seen)


def read(data, kind, llm):
    return read_pdf(data, llm) if kind == "pdf" else read_pptx(data, llm)
