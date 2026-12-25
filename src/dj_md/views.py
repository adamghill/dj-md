from pathlib import Path
from urllib.parse import quote

from django.conf import settings
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import render
from django.template import RequestContext

from dj_md.documents import compile_markdown
from dj_md.pages import MarkdownFolder


def markdown_page(
    request: HttpRequest,
    slug: str = "",
    *,
    directory: Path,
    template: str,
    django_tags: bool,
    extensions: frozenset[str],
) -> HttpResponse:
    suffix = f"{slug}/" if settings.APPEND_SLASH else slug
    root_url = quote(request.path.removesuffix(suffix) if slug else request.path)
    page = MarkdownFolder(directory, root_url=root_url).get(slug)

    if page is None or not page.is_visible:
        raise Http404(f"No Markdown page for '{slug}'")

    document = compile_markdown(
        page.body,
        str(page.path),
        django_tags=django_tags,
        extensions=extensions,
        root_url=root_url,
        source_path=page.source_path,
    )
    context = {**page.metadata, "title": page.title, "slug": page.slug, "page": page}
    content = document.render_content(RequestContext(request, context))
    toc = document.render_toc(RequestContext(request, context))

    return render(
        request,
        page.metadata.get("template") or template,
        {**context, "content": content, "toc": toc},
    )
