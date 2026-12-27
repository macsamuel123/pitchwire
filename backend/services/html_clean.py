"""Clean model-written deck HTML down to a short allow-list (M56).

The deck model fills seven slide placeholders. Only that slide content is kept: the page around
it (head, styles, navigation script) is rendered again from ``prompts/deck_scaffold.j2``. Inside
a slide, only the tags in ``TAGS`` survive, each with at most a ``class`` attribute made of
plain class-name characters. Scripts, styles, frames, images, forms, SVG, event handlers,
inline styles and links are all dropped; the content of script-like tags is dropped too.
Text is re-escaped, so nothing the model writes can become markup the browser runs.
"""

from __future__ import annotations

import re
from html import escape
from html.parser import HTMLParser

TAGS = frozenset(
    {
        "div", "p", "h1", "h2", "h3", "h4", "span", "ul", "ol", "li", "strong", "em",
        "b", "i", "br", "small", "blockquote",
    }
)  # fmt: skip
VOID = frozenset({"br"})
# Tags whose content is thrown away with them.
DROP_CONTENT = frozenset(
    {
        "script", "style", "iframe", "object", "embed", "svg", "math", "template",
        "noscript", "textarea", "select", "title", "head", "frame", "frameset", "applet",
    }
)  # fmt: skip
_CLASS = re.compile(r"^[A-Za-z0-9 _-]{1,100}$")
_SLIDE = re.compile(
    r"<section\b[^>]*\bid=[\"']?slide-(\d+)[\"']?[^>]*>(.*?)</section\s*>", re.I | re.S
)
_FOOTER = re.compile(r"<footer\b.*?</footer\s*>", re.I | re.S)
_BODY = re.compile(r"<body\b[^>]*>(.*?)(?:</body\s*>|$)", re.I | re.S)
SLIDES = 7


class _Cleaner(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.open: list[str] = []
        self.dropping = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in DROP_CONTENT:
            self.dropping += 1
            return
        if self.dropping or tag not in TAGS:
            return
        classes = [v for k, v in attrs if k == "class" and v and _CLASS.match(v)]
        attr = f' class="{escape(classes[0], quote=True)}"' if classes else ""
        self.out.append(f"<{tag}{attr}>")
        if tag not in VOID:
            self.open.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in DROP_CONTENT:
            return
        self.handle_starttag(tag, attrs)
        if tag in TAGS and tag not in VOID and self.open and self.open[-1] == tag:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in DROP_CONTENT:
            self.dropping = max(0, self.dropping - 1)
            return
        if self.dropping or tag not in TAGS or tag in VOID or tag not in self.open:
            return
        while self.open:  # close anything left open inside it, so the nesting stays valid
            last = self.open.pop()
            self.out.append(f"</{last}>")
            if last == tag:
                break

    def handle_data(self, data: str) -> None:
        if not self.dropping:
            self.out.append(escape(data, quote=False))

    def result(self) -> str:
        self.close()
        return "".join(self.out) + "".join(f"</{t}>" for t in reversed(self.open))


def clean(html: str) -> str:
    """``html`` reduced to the allow-list, with all text escaped."""
    cleaner = _Cleaner()
    cleaner.feed(html)
    return cleaner.result().strip()


def slides(html: str) -> list[str]:
    """The cleaned content of each of the deck's seven slides, in order. A slide the model left
    out is empty. When the model ignored the scaffold, its whole body goes on the first slide."""
    found = ["" for _ in range(SLIDES)]
    matches = list(_SLIDE.finditer(html))
    for match in matches:
        index = int(match.group(1))
        if 0 <= index < SLIDES:
            found[index] = clean(_FOOTER.sub("", match.group(2)))
    if not matches:
        body = _BODY.search(html)
        found[0] = clean(body.group(1) if body else html)
    return found
