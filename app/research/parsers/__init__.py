"""HTML text and link extraction parsers for Opportunity Scout."""

from __future__ import annotations

import urllib.parse
from html.parser import HTMLParser
from typing import List, Tuple

from app.utils.text import clean_whitespace
from app.utils.urls import is_safe_url_reference as is_safe_url


class SimpleHTMLParser(HTMLParser):
    """Stateless in-memory parser that extracts text and hyperlinks from raw HTML."""

    def __init__(self, base_url: str = "") -> None:
        super().__init__()
        self.base_url = base_url
        self.title: str = ""
        self._in_title = False
        self._skip_depth = 0
        self._text_chunks: List[str] = []
        self.links: List[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_lower = tag.lower()
        if tag_lower in ("script", "style", "noscript", "svg"):
            self._skip_depth += 1
        elif tag_lower == "title":
            self._in_title = True
        elif tag_lower == "a":
            for attr_name, attr_val in attrs:
                if attr_name.lower() == "href" and attr_val:
                    full_url = urllib.parse.urljoin(self.base_url, attr_val.strip())
                    if is_safe_url(full_url):
                        self.links.append(full_url)

    def handle_endtag(self, tag: str) -> None:
        tag_lower = tag.lower()
        if tag_lower in ("script", "style", "noscript", "svg") and self._skip_depth > 0:
            self._skip_depth -= 1
        elif tag_lower == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if self._in_title:
            self.title += data
        else:
            self._text_chunks.append(data)

    def get_extracted_text(self) -> str:
        raw_text = " ".join(self._text_chunks)
        return clean_whitespace(raw_text)


def parse_html_page(html_content: str, base_url: str = "") -> Tuple[str, str, List[str]]:
    """Parse raw HTML in memory, returning (title, clean_text, unique_links)."""
    if not html_content:
        return ("", "", [])

    parser = SimpleHTMLParser(base_url=base_url)
    try:
        parser.feed(html_content)
    except Exception:
        pass

    return (
        clean_whitespace(parser.title),
        parser.get_extracted_text(),
        list(dict.fromkeys(parser.links)),  # Preserve order, unique
    )
