"""Turn a tutorial URL or an uploaded notebook into an Extraction.

Tutorial content is untrusted data: it is parsed here, never executed or imported.
"""

import httpx

from app.config import Settings
from app.extract.blocks import build_blocks
from app.extract.errors import AUTOMATED_READING_BLOCKED, ExtractionError
from app.extract.fetch import check_url, fetch_url
from app.extract.html_page import page_metadata, parse_html_blocks
from app.extract.libs import IMPORT_TO_PYPI, detect_packages, library_fields
from app.extract.markdown_doc import parse_markdown
from app.extract.notebook import parse_notebook
from app.extract.paste import PastedCode, extract_paste
from app.extract.reader import read_page
from app.extract.routing import Route, route_url
from app.extract.rst_doc import parse_rst
from app.extract.stackexchange import extract_stackoverflow
from app.models import DateSource, Extraction, SourceFormat, SourceKind

__all__ = [
    "IMPORT_TO_PYPI",
    "ExtractionError",
    "PastedCode",
    "Route",
    "detect_packages",
    "extract_notebook",
    "extract_paste",
    "extract_url",
    "route_url",
    "check_url",
]

MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024


def _fetch(client: httpx.Client, urls: tuple[str, ...]) -> tuple[str, bytes]:
    """Download the first URL that answers 200; (url, body)."""
    for url in urls:
        status, content = fetch_url(client, url, max_bytes=MAX_DOWNLOAD_BYTES)
        if status == 404 and len(urls) > 1:
            continue
        if status in (401, 403, 429):
            raise ExtractionError(AUTOMATED_READING_BLOCKED)
        if status == 404:
            raise ExtractionError(
                "The tutorial page wasn't found. Check the link or use Paste code."
            )
        if status >= 400:
            raise ExtractionError(
                f"The site returned HTTP {status}. Try again or use the bookmarklet or Paste code."
            )
        return url, content
    raise ExtractionError(
        "No README was found. Open the repository and use Paste code for the example."
    )


def extract_notebook(filename: str, data: bytes) -> Extraction:
    """An uploaded notebook. `filename` becomes the extraction's source."""
    return parse_notebook(filename, data, source_kind=SourceKind.NOTEBOOK)


def extract_url(url: str, client: httpx.Client, settings: Settings | None = None) -> Extraction:
    """Fetch and parse a tutorial URL. Raises ExtractionError when that is not possible.

    With `settings`, a generic page that loads fine but holds no code may be read through a
    configured page reader (JavaScript-rendered pages only; see reader.py).
    """
    check_url(url)
    route = route_url(url)

    if route.kind == "stackoverflow":
        return extract_stackoverflow(
            url, client, question_id=route.question_id, answer_id=route.answer_id
        )

    fetched_url, content = _fetch(client, route.fetch_urls)

    if route.kind == "notebook":
        return parse_notebook(url, content, source_kind=SourceKind.URL)

    if route.kind == "github_readme":
        parse = parse_rst if fetched_url.lower().endswith(".rst") else parse_markdown
        title, raws = parse(content.decode("utf-8", errors="replace"))
        blocks = build_blocks(raws)
        return Extraction(
            source_kind=SourceKind.URL,
            source_format=SourceFormat.GITHUB_README,
            source=url,
            title=title,
            blocks=blocks,
            **library_fields(blocks),
        )

    title, published = page_metadata(content, url)
    raws = parse_html_blocks(content)
    if not raws and settings is not None:
        page = read_page(url, settings, client)
        if page is not None:
            blocks = build_blocks(page.blocks)
            return Extraction(
                source_kind=SourceKind.URL,
                source_format=SourceFormat.HTML,
                source=url,
                title=page.title or title,
                published=published,
                date_source=DateSource.PAGE if published else DateSource.UNKNOWN,
                blocks=blocks,
                **library_fields(blocks),
                fetched_via=page.provider,
            )
    blocks = build_blocks(raws)
    return Extraction(
        source_kind=SourceKind.URL,
        source_format=SourceFormat.HTML,
        source=url,
        title=title,
        published=published,
        date_source=DateSource.PAGE if published else DateSource.UNKNOWN,
        blocks=blocks,
        **library_fields(blocks),
    )
