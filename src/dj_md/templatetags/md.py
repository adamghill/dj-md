from django import template
from django.template import Context, Engine, TemplateDoesNotExist, TemplateSyntaxError
from django.utils.safestring import SafeString

from dj_md.documents import compile_markdown, parse_frontmatter
from dj_md.pages import MarkdownFolder, Page

register = template.Library()


def _read_template(engine: Engine, name: str) -> tuple[str, str]:
    """Read a file from the template directories without compiling it as a Django template."""

    tried = []

    for loader in engine.template_loaders:
        for origin in loader.get_template_sources(name):
            try:
                return origin.loader.get_contents(origin), origin.name
            except TemplateDoesNotExist:
                tried.append((origin, "Source does not exist"))

    raise TemplateDoesNotExist(name, tried=tried)


@register.simple_tag(takes_context=True)
def include_md(context: Context, name: str, **kwargs) -> SafeString:
    """Render a Markdown file from a template directory with the current context.

    Example:
        {% include_md "snippets/pricing.md" plan="Pro" %}
    """

    assert context.template is not None, "set while a template is rendering"
    engine = context.template.engine
    text, path = _read_template(engine, name)
    metadata, body = parse_frontmatter(text, path)
    document = compile_markdown(body, path, engine=engine)

    with context.push(**{**metadata, **kwargs}):
        return document.render_content(context)


@register.simple_tag(takes_context=True)
def md_pages(
    context: Context,
    directory: str = "",
    order_by: str = "slug",
    folder: MarkdownFolder | None = None,
) -> list[Page]:
    """List the pages in a directory. Defaults to the folder that the current page is from.

    Example:
        {% md_pages "articles" order_by="-date" as articles %}
    """

    if folder is None:
        page = context.get("page")

        if not isinstance(page, Page):
            raise TemplateSyntaxError(
                "'md_pages' requires `folder` when it is not used in a Markdown page."
            )

        folder = page.folder

    return folder.pages(directory, order_by=order_by)
