from collections.abc import Iterable
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from django.urls import URLPattern, path

from dj_md.renderer import validate_extensions
from dj_md.views import markdown_page


def markdown_urls(
    directory: str | Path,
    *,
    template: str = "dj_md/page.html",
    name: str = "markdown",
    django_tags: bool = True,
    extensions: Iterable[str] = (),
) -> list[URLPattern]:
    """URL patterns which serve every Markdown file in a directory.

    Example:
        path("docs/", include(markdown_urls(BASE_DIR / "docs", name="docs")))
    """

    directory = Path(directory)

    if not directory.is_dir():
        raise ImproperlyConfigured(f"Markdown directory does not exist: {directory}")

    kwargs = {
        "directory": directory,
        "template": template,
        "django_tags": django_tags,
        "extensions": validate_extensions(extensions),
    }

    return [
        path("", markdown_page, kwargs, name=name),
        path("<path:slug>/", markdown_page, kwargs, name=name),
    ]
