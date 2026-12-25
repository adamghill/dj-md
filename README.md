# dj-md

> Integrate Markdown into Django

`dj-md` serves a folder of Markdown files from an existing Django project. There is no build step or management command.

## Features 🤩

- Serve a directory of Markdown files with one line in `urls.py`
- Use Django template tags and variables inside of Markdown
- Include Markdown files in Django templates
- GitHub Flavored Markdown: tables, footnotes, task lists, strikethrough, and alerts
- Frontmatter, table of contents, and code highlighting with [Pygments](https://pygments.org)
- Fast parsing with [pyromark](https://github.com/monosans/pyromark), which is written in Rust

## Installation 🚀

Requires Python 3.11+ and Django 5.2+.

1. `uv add dj-md`
2. Add `"dj_md"` to `INSTALLED_APPS`

## Serve a folder

```python
# urls.py
from django.urls import include, path
from dj_md import markdown_urls

urlpatterns = [
    path("docs/", include(markdown_urls(BASE_DIR / "docs", name="docs", template="docs/page.html"))),
]
```

| File | URL |
|---|---|
| `docs/index.md` | `/docs/` |
| `docs/install.md` | `/docs/install/` |
| `docs/guides/index.md` | `/docs/guides/` |

URLs end in a slash unless `APPEND_SLASH` is `False`.

Link to a page with `{% url "docs" slug="install" %}`. If the folder is served from `""`, put it last in `urlpatterns` because it matches every URL.

`markdown_urls` arguments:

- `template`: template for every page; defaults to a minimal `dj_md/page.html`
- `name`: URL name; defaults to `"markdown"`
- `django_tags`: set to `False` to show `{{ }}` and `{% %}` as plain text
- `extensions`: any of `"wikilinks"`, `"math"`, and `"definition_lists"`

### Links

- Relative links to other Markdown files, like `[Install](../install.md#linux)`, go to the page's URL. The same link works on GitHub.
- Bare URLs, like `https://example.com`, become links.
- With the `"wikilinks"` extension, `[[guides/setup|Setup]]` links to a page by its path from the top of the folder.

### Template context

- `content`: the rendered HTML
- `toc`: nested list of links to each heading
- `title`: from the frontmatter, or based on the file name
- `slug`: the path of the page, e.g. `guides/setup`
- `page`: the page, including `page.url`
- everything in the frontmatter

### Frontmatter

```markdown
---
title: Installation
template: docs/wide.html
draft: true
---
```

`template` overrides the template for one page. Pages with `draft: true` are a 404 and are not listed unless `DEBUG` is `True`.

## Django tags in Markdown

```markdown
# Hi {{ request.user.first_name }}

{% if request.user.is_staff %}
[Go to the admin]({% url "admin:index" %})
{% endif %}
```

- Tags inside of code are displayed, not executed. `{% verbatim %}` isn't needed.
- To show a tag outside of code, escape it: `\{\{ name \}\}`.
- `{% load md %}` is automatic. Other libraries need `{% load %}`, or to be in the `builtins` template option.
- Don't indent the contents of a tag by four spaces, because that is a code block in Markdown.
- A tag on its own line ends the current paragraph, list, or table. To loop over table rows, use an HTML `<table>`.

## Template tags

```html
{% load md %}

{% include_md "snippets/pricing.md" plan="Pro" %}
```

`include_md` finds files in the template directories. The file can use the current context, its own frontmatter, and any keyword arguments.

```html
{% md_pages "articles" order_by="-date" as articles %}

{% for article in articles %}
<a href="{{ article.url }}">{{ article.title }}</a> {{ article.description }}
{% endfor %}
```

`md_pages` lists the pages in a directory of the current page's folder. In any other template, pass in a `folder`:

```python
from dj_md import MarkdownFolder

context = {"docs": MarkdownFolder(BASE_DIR / "docs", root_url="/docs/")}
```

```html
{% md_pages "articles" folder=docs as articles %}
```

## Use in Python

`convert_markdown` is for libraries that find and render files themselves.

```python
from dj_md import convert_markdown

content, toc = convert_markdown("# Hi {{ name }}", code_css_class="codehilite")
```

`content` and `toc` are Django template source, so render them with a template engine. With `django_tags=False`, they are HTML. Frontmatter isn't parsed.

## Styles

`dj_md/dj_md.css` has styles for alerts and highlighted code, including dark mode.

```html
<link rel="stylesheet" href="{% static 'dj_md/dj_md.css' %}">
```

## Security

Only serve Markdown that you trust. Raw HTML in Markdown is not sanitized, and Django tags can read anything in the template context. `django_tags=False` stops tags from being executed, but does **not** make untrusted Markdown safe.

## What's with the name?

Markdown is abbreviated as `md`, which is the same as `Medicinae Doctor`, aka a doctor.

## Development 🧪

`just sync` sets up the environment and `just check` lints, type-checks, and tests.

## Inspiration 😍

- [Coltrane](https://github.com/adamghill/coltrane)

## License

[MIT](LICENSE)
