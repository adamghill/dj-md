"""Convert Markdown to HTML. This is the only module that knows about `pyromark`."""

import posixpath
import re
from collections.abc import Iterable
from html import escape, unescape
from urllib.parse import quote, unquote

import pyromark
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.template.base import tag_re
from django.utils.text import slugify
from pygments import highlight
from pygments.formatters.html import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

from dj_md.placeholders import Placeholders, escape_braces

BASE_OPTIONS = (
    pyromark.Options.ENABLE_TABLES
    | pyromark.Options.ENABLE_FOOTNOTES
    | pyromark.Options.ENABLE_STRIKETHROUGH
    | pyromark.Options.ENABLE_TASKLISTS
    | pyromark.Options.ENABLE_GFM
    | pyromark.Options.ENABLE_HEADING_ATTRIBUTES
)

EXTENSIONS = {
    "definition_lists": pyromark.Options.ENABLE_DEFINITION_LIST,
    "math": pyromark.Options.ENABLE_MATH,
    "wikilinks": pyromark.Options.ENABLE_WIKILINKS,
}

ALERT_RE = re.compile(r'<blockquote class="markdown-alert-(\w+)">')
# Relative links to other Markdown files; `:` would be a scheme
MD_LINK_RE = re.compile(r'(<a\s[^>]*?href=")([^"?#:]+\.md)(?=["?#])')
URL_RE = re.compile(r"https?://[^\s<>|`\\\[\]]+")

Heading = tuple[int, str, str]  # level, id, title HTML
Edit = tuple[int, int, str]  # start byte, end byte, replacement


def validate_extensions(extensions: Iterable[str]) -> frozenset[str]:
    if unknown := set(extensions) - set(EXTENSIONS):
        raise ImproperlyConfigured(
            f"Unknown Markdown extensions: {', '.join(sorted(unknown))}. Available: {', '.join(EXTENSIONS)}."
        )

    return frozenset(extensions)


def page_url(root_url: str, slug: str) -> str:
    """The URL for a page, which ends in a slash when `APPEND_SLASH` is enabled."""

    if not slug:
        return root_url

    return f"{root_url}{quote(slug)}{'/' if settings.APPEND_SLASH else ''}"


def path_to_slug(path: str) -> str:
    """`guides/setup.md` to `guides/setup`, and `guides/index.md` to `guides`."""

    slug = path.removesuffix(".md")

    return "" if slug == "index" else slug.removesuffix("/index")


def convert_markdown(
    text: str,
    *,
    django_tags: bool = True,
    extensions: Iterable[str] = (),
    code_css_class: str = "highlight",
    root_url: str = "",
    source_path: str | None = None,
) -> tuple[str, str]:
    """Convert Markdown to `(content, toc)` HTML.

    `source_path` is the file's path inside of the served folder. Without it, links to other Markdown files
    are not changed.

    `code_css_class` is for the element around highlighted code.

    With `django_tags`, both are Django template source which still needs to be rendered.
    """

    text = text.replace("\r\n", "\n")
    placeholders = Placeholders(text)

    if django_tags:
        text = placeholders.mask(text)

    options = BASE_OPTIONS
    for extension in validate_extensions(extensions):
        options |= EXTENSIONS[extension]

    text, headings = _prepare(text, options, placeholders, root_url)

    def _highlight(language: str | None, code: str) -> str:
        html = _highlight_code(
            placeholders.restore(language or ""), placeholders.restore(code), code_css_class
        )

        return escape_braces(html) if django_tags else html

    content = pyromark.html(text, options=options, highlight=_highlight)
    content = ALERT_RE.sub(_alert, content)

    if source_path is not None:
        content = _link_pages(content, placeholders, root_url, posixpath.dirname(source_path))

    toc = _build_toc(headings)

    if django_tags:
        return placeholders.restore_html(content), placeholders.restore_html(toc)

    return content, toc


def _alert(match: re.Match) -> str:
    kind = match[1]

    return (
        f'<blockquote class="markdown-alert markdown-alert-{kind}">\n'
        f'<p class="markdown-alert-title">{kind.capitalize()}</p>'
    )


def _link_pages(html: str, placeholders: Placeholders, root_url: str, directory: str) -> str:
    """Point links to other Markdown files, e.g. `../install.md#linux`, at the page's URL."""

    def _link(match: re.Match) -> str:
        path = posixpath.normpath(posixpath.join(directory, unquote(unescape(match[2]))))

        # Leave links that are outside of the folder, or only known when the template is rendered
        if path.startswith(("/", "../")) or placeholders.prefix in path:
            return str(match[0])

        return f"{match[1]}{escape(page_url(root_url, path_to_slug(path)))}"

    return MD_LINK_RE.sub(_link, html)


def _highlight_code(language: str, code: str, css_class: str) -> str:
    if language:
        # Plain HTML highlighting ignores Django syntax
        lexer_name = "html+django" if language == "html" and tag_re.search(code) else language

        formatter = HtmlFormatter(cssclass=css_class, wrapcode=True)

        try:
            return str(highlight(code, get_lexer_by_name(lexer_name), formatter))
        except ClassNotFound:
            pass

    language_class = f' class="language-{escape(language)}"' if language else ""

    return f"<pre><code{language_class}>{escape(code)}</code></pre>\n"


def _prepare(
    text: str, options: pyromark.Options, placeholders: Placeholders, root_url: str
) -> tuple[str, list[Heading]]:
    """Add ids to headings, link bare URLs, and point wikilinks at real URLs by editing the Markdown source."""

    source = text.encode()
    events = list(pyromark.events_with_range(text, options=options))

    # Ids chosen by the author always win over generated ones
    used_ids: set[str] = set()
    for event, _ in events:
        match event:
            case {"Start": {"Heading": {"id": str(author_id)}}}:
                used_ids.add(author_id)

    headings: list[Heading] = []
    edits: list[Edit] = []
    heading_id: str | None = None
    has_attributes = in_heading = False
    title_text = title_html = ""
    no_link_depth = url_end = 0

    for event, byte_range in events:
        start, end = byte_range["start"], byte_range["end"]

        match event:
            case {"Start": {"Link": _} | {"Image": _} | {"CodeBlock": _}}:
                no_link_depth += 1
            case {"End": "Link" | "Image" | "CodeBlock"}:
                no_link_depth -= 1
            case {"InlineHtml": str(tag)} if re.match(r"</?a[\s>]", tag, re.IGNORECASE):
                no_link_depth += -1 if tag.startswith("</") else 1
            case {"Text": _} if no_link_depth <= 0 and start >= url_end:
                if url_edits := _bare_url_edits(source, start, end, placeholders):
                    edits.extend(url_edits)
                    url_end = url_edits[-1][1]

        match event:
            case {"Start": {"Link": {"link_type": {"WikiLink": _}}}}:
                if edit := _wikilink_edit(source, start, end, root_url):
                    edits.append(edit)
            case {"Start": {"Heading": {"id": id_, "classes": classes, "attrs": attrs}}}:
                heading_id = str(id_) if id_ else None
                has_attributes = bool(classes or attrs)
                in_heading = True
                title_text = title_html = ""
            case {"End": {"Heading": str(level)}}:
                if not heading_id:
                    heading_id = _unique_id(
                        slugify(placeholders.restore(title_text)) or "section", used_ids
                    )
                    edits.append(
                        _heading_edit(source, start, end, heading_id, has_attributes=has_attributes)
                    )

                headings.append((int(level[1:]), heading_id, title_html.strip()))
                in_heading = False
            case {"Text": str(text_)} if in_heading:
                title_text += text_
                title_html += escape(text_)
            case {"Code": str(code)} if in_heading:
                title_text += code
                title_html += f"<code>{escape(code)}</code>"
            case "SoftBreak" | "HardBreak" if in_heading:
                title_text += " "
                title_html += " "

    for start, end, replacement in sorted(edits, reverse=True):
        source = source[:start] + replacement.encode() + source[end:]

    return source.decode(), headings


def _unique_id(base: str, used_ids: set[str]) -> str:
    heading_id = base
    count = 1

    while heading_id in used_ids:
        heading_id = f"{base}-{count}"
        count += 1

    used_ids.add(heading_id)

    return heading_id


def _heading_edit(
    source: bytes, start: int, end: int, heading_id: str, *, has_attributes: bool
) -> Edit:
    lines = source[start:end].rstrip().split(b"\n")

    # The last line of `Title\n---` is the underline
    if not lines[0].startswith(b"#") and len(lines) > 1:
        lines.pop()

    position = start + len(b"\n".join(lines).rstrip())

    if has_attributes and source[:position].endswith(b"}"):
        return (position - 1, position - 1, f" #{heading_id}")

    return (position, position, f" {{#{heading_id}}}")


def _bare_url_edits(source: bytes, start: int, end: int, placeholders: Placeholders) -> list[Edit]:
    """Change `https://example.com` to `<https://example.com>`, with GitHub's rules for trailing punctuation."""

    edits: list[Edit] = []
    text = source[start:end].decode()

    for match in URL_RE.finditer(text):
        before = placeholders.remove(text[: match.start()])

        if before[-1:].isalnum():
            continue

        # Markdown syntax can end the text early, e.g. the emphasis in `https://example.com/_a_/`
        url_start = start + len(text[: match.start()].encode())
        line = source[url_start:].partition(b"\n")[0].decode()
        full_match = URL_RE.match(line)
        assert full_match, "the line starts with the URL that was just found"
        url = placeholders.before_block_tag(full_match[0])

        while url.endswith(tuple("?!.,:;*_~'\"")) or (
            url.endswith(")") and url.count(")") > url.count("(")
        ):
            url = url[:-1]

        if url.partition("://")[2]:
            edits.append((url_start, url_start + len(url.encode()), f"<{url}>"))

    return edits


def _wikilink_edit(source: bytes, start: int, end: int, root_url: str) -> Edit | None:
    """Change `[[guides/setup#install|Setup]]` to `[Setup](</docs/guides/setup/#install>)`."""

    target, _, label = (
        source[start:end].decode().removeprefix("[[").removesuffix("]]").partition("|")
    )
    path, hash_, fragment = target.strip().partition("#")

    if not path or path.startswith("/") or "://" in path:
        return None

    return (
        start,
        end,
        f"[{label or target}](<{page_url(root_url, path_to_slug(path))}{hash_}{fragment}>)",
    )


def _build_toc(headings: list[Heading]) -> str:
    html = ""
    levels: list[int] = []

    for level, heading_id, title in headings:
        while len(levels) > 1 and level < levels[-1]:
            html += "</li></ul>"
            levels.pop()

        if not levels or level > levels[-1]:
            html += "<ul>"
            levels.append(level)
        else:
            html += "</li>"
            levels[-1] = level

        html += f'<li><a href="#{escape(heading_id)}">{title}</a>'

    return html + "</li></ul>" * len(levels)
