from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import frontmatter
from django.template import Context, Engine, Origin, Template
from django.utils.safestring import SafeString, mark_safe

from dj_md.renderer import convert_markdown


@lru_cache(maxsize=2048)
def _parse_frontmatter(text: str, name: str) -> tuple[dict[str, Any], str]:
    try:
        metadata, body = frontmatter.parse(text)
    except Exception as e:
        e.add_note(f"Invalid frontmatter in {name}")
        raise

    return {str(key): value for key, value in metadata.items()}, body


def parse_frontmatter(text: str, name: str) -> tuple[dict[str, Any], str]:
    """Split text into `(metadata, body)`. Cached because parsing YAML is slower than parsing Markdown."""

    metadata, body = _parse_frontmatter(text, name)

    return metadata.copy(), body


@dataclass(frozen=True)
class Document:
    """Converted Markdown which is ready to be rendered with a context."""

    content: Template | SafeString
    toc: Template | SafeString

    def render_content(self, context: Context) -> SafeString:
        return _render(self.content, context)

    def render_toc(self, context: Context) -> SafeString:
        return _render(self.toc, context)


def _render(source: Template | SafeString, context: Context) -> SafeString:
    return source.render(context) if isinstance(source, Template) else source


@lru_cache(maxsize=512)
def _compile(
    body: str,
    name: str,
    *,
    engine: Engine,
    django_tags: bool,
    extensions: frozenset[str],
    root_url: str,
    source_path: str | None,
) -> Document:
    content, toc = convert_markdown(
        body,
        django_tags=django_tags,
        extensions=extensions,
        root_url=root_url,
        source_path=source_path,
    )

    if not django_tags:
        return Document(content=mark_safe(content), toc=mark_safe(toc))  # noqa: S308

    def _template(html: str) -> Template:
        return Template("{% load md %}" + html, origin=Origin(name), name=name, engine=engine)

    return Document(content=_template(content), toc=_template(toc))


def compile_markdown(
    body: str,
    name: str,
    *,
    engine: Engine | None = None,
    django_tags: bool = True,
    extensions: Iterable[str] = (),
    root_url: str = "",
    source_path: str | None = None,
) -> Document:
    """Convert Markdown, reusing the previous result when the text and options have not changed."""

    return _compile(
        body,
        name,
        engine=engine or Engine.get_default(),
        django_tags=django_tags,
        extensions=frozenset(extensions),
        root_url=root_url,
        source_path=source_path,
    )
