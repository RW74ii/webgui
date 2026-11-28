"""Подключение отдельных CSS/JS без изменения HTML на диске."""
from __future__ import annotations

from html import escape
from html.parser import HTMLParser
from urllib.parse import unquote, urljoin, urlsplit


class _DocumentParser(HTMLParser):
    """Собрать ссылки и позиции реальных закрывающих head/body."""

    def __init__(self, document: str, document_url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base_url = urljoin("http://webgui.local/", document_url)
        self.styles: set[str] = set()
        self.scripts: set[str] = set()
        self.head_end: int | None = None
        self.body_end: int | None = None
        self.line_offsets = [0]
        for index, char in enumerate(document):
            if char == "\n":
                self.line_offsets.append(index + 1)

    def _key(self, url: str) -> str:
        """Сравнивать URL без query/fragment, но с учётом origin и пути."""
        parsed = urlsplit(urljoin(self.base_url, url))
        return f"{parsed.scheme}://{parsed.netloc}{unquote(parsed.path)}"

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Учесть link/script; комментарии и текст JavaScript не считаются тегами."""
        attributes = dict(attrs)
        if tag == "link" and attributes.get("href") is not None:
            self.styles.add(self._key(attributes["href"] or ""))
        elif tag == "script" and attributes.get("src") is not None:
            self.scripts.add(self._key(attributes["src"] or ""))

    def handle_endtag(self, tag: str) -> None:
        """Запомнить позицию перед первым подходящим закрывающим тегом."""
        line, column = self.getpos()
        offset = self.line_offsets[line - 1] + column
        if tag == "head" and self.head_end is None:
            self.head_end = offset
        elif tag == "body" and self.body_end is None:
            self.body_end = offset


def inject_resources(
    document: str,
    document_url: str,
    css_url: str | None = None,
    js_url: str | None = None,
) -> str:
    """Вставить недостающие ресурсы; без параметров вернуть исходный текст."""
    if css_url is None and js_url is None:
        return document
    parser = _DocumentParser(document, document_url)
    parser.feed(document)
    parser.close()
    insertions: list[tuple[int, str]] = []
    if css_url is not None and parser._key(css_url) not in parser.styles:
        position = parser.head_end if parser.head_end is not None else 0
        insertions.append((position, f'\n<link rel="stylesheet" href="{escape(css_url, quote=True)}">\n'))
    if js_url is not None and parser._key(js_url) not in parser.scripts:
        position = parser.body_end if parser.body_end is not None else len(document)
        insertions.append((position, f'\n<script src="{escape(js_url, quote=True)}"></script>\n'))
    # Вставляем справа налево, чтобы не менять ещё не обработанные позиции.
    for position, snippet in sorted(insertions, key=lambda item: item[0], reverse=True):
        document = document[:position] + snippet + document[position:]
    return document
