# Agent notes for dj-md

Serves and includes Markdown files in Django, without a build step. This library follows
`../django-lib-conventions/docs/conventions.md`; `just audit ../dj-md` there reports drift.

## Layout

- `placeholders.py`: hides Django tags from the Markdown parser, then restores them. Tags inside
  `<code>` are escaped so that they are displayed.
- `renderer.py`: Markdown to HTML. The only module that imports `pyromark`.
- `documents.py`: frontmatter, and the cache of compiled documents (keyed on the text, not the file).
- `pages.py`: finds files for a slug. Slugs come from the URL, so every path goes through `_find`.
- `urls.py`, `views.py`, `templatetags/md.py`: the public API.

## Rules

- One flavor: GitHub's. Don't add a flavor setting or other file formats.
- Django tags in Markdown are on by default.
- `renderer._prepare` edits the Markdown source by byte range. Any edit to text must skip code blocks.

## Django internals

Re-check these for each Django release:

- `django.template.base.tag_re`
- `Engine.template_loaders`, `Loader.get_template_sources`, `Loader.get_contents`, `Origin.loader`
- `Context.template.engine`

## Commands

`just sync`, `just check` (before every commit), `just matrix`, `just bench`.
