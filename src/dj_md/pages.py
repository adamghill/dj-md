from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from django.conf import settings

from dj_md.documents import parse_frontmatter
from dj_md.renderer import page_url, path_to_slug


@dataclass(frozen=True)
class Page:
    """A Markdown file. Frontmatter is available as attributes, e.g. `page.description`."""

    slug: str
    path: Path
    url: str
    folder: "MarkdownFolder" = field(repr=False)
    metadata: dict[str, Any] = field(repr=False, hash=False)
    body: str = field(repr=False)

    def __getattr__(self, name: str) -> Any:
        # Only called when there isn't a real attribute with this name
        if not name.startswith("_") and name in self.metadata:
            return self.metadata[name]

        raise AttributeError(name)

    @property
    def source_path(self) -> str:
        """The file's path inside of its folder, e.g. `guides/setup.md`."""

        return self.path.relative_to(self.folder.directory.resolve()).as_posix()

    @property
    def title(self) -> str:
        if title := self.metadata.get("title"):
            return str(title)

        name = self.slug.rpartition("/")[2] or self.folder.directory.name

        return name.replace("-", " ").replace("_", " ").capitalize()

    @property
    def draft(self) -> bool:
        return str(self.metadata.get("draft", "")).lower() in ("true", "1", "yes")

    @property
    def is_visible(self) -> bool:
        """Drafts are only visible while developing."""

        return settings.DEBUG or not self.draft


def _sort_key(value: Any) -> tuple[int, Any]:
    """Allow missing values, numbers, dates, and strings to be sorted together."""

    if value is None:
        return (0, "")

    if isinstance(value, int | float):
        return (1, value)

    return (2, str(value))


@dataclass(frozen=True)
class MarkdownFolder:
    directory: Path
    root_url: str = ""

    def get(self, slug: str) -> Page | None:
        """Get the page for a slug, or `None` if there isn't one."""

        parts = slug.split("/") if slug else []

        # `index` is served from its parent's URL; hidden files are never served
        if any(not part or part.startswith(".") for part in parts) or (
            parts and parts[-1] == "index"
        ):
            return None

        for name in (f"{slug}.md", f"{slug}/index.md") if slug else ("index.md",):
            if path := self._find(name):
                return self._load(path, slug)

        return None

    def pages(self, directory: str = "", order_by: str = "slug") -> list[Page]:
        """Get all visible pages below a directory, except for the directory's own index."""

        directory = directory.strip("/")
        base = (self.directory / directory).resolve()
        root = self.directory.resolve()

        if not base.is_relative_to(root) or not base.is_dir():
            raise FileNotFoundError(
                f"Markdown directory does not exist: {self.directory / directory}"
            )

        pages = []

        for path in base.rglob("*.md"):
            relative_path = path.relative_to(root)

            if (
                any(part.startswith(".") for part in relative_path.parts)
                or path == base / "index.md"
            ):
                continue

            page = self.get(path_to_slug(relative_path.as_posix()))

            # `a.md` hides `a/index.md` since they have the same URL
            if page and page.path == path and page.is_visible:
                pages.append(page)

        key = order_by.removeprefix("-")
        pages.sort(key=lambda page: page.slug)
        pages.sort(
            key=lambda page: _sort_key(getattr(page, key, None)), reverse=order_by.startswith("-")
        )

        return pages

    def _find(self, name: str) -> Path | None:
        try:
            path = (self.directory / name).resolve()

            if path.is_relative_to(self.directory.resolve()) and path.is_file():
                return path
        except (OSError, ValueError):
            # The slug comes from the URL, so it can be too long or have null bytes
            pass

        return None

    def _load(self, path: Path, slug: str) -> Page:
        metadata, body = parse_frontmatter(path.read_text(encoding="utf-8"), str(path))

        return Page(
            slug=slug,
            path=path,
            url=page_url(self.root_url, slug),
            folder=self,
            metadata=metadata,
            body=body,
        )
