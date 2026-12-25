import re

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.template import Context

from dj_md.documents import compile_markdown
from dj_md.renderer import convert_markdown, validate_extensions


def render(text, context=None, **kwargs):
    return (
        compile_markdown(text, "test.md", **kwargs).render_content(Context(context or {})).strip()
    )


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('Go {% url "home" %} now', "<p>Go /home/ now</p>"),
        ('[a]({% url "home" %})', '<p><a href="/home/">a</a></p>'),
        ('Hi {{ nope|default:"you" }}', "<p>Hi you</p>"),
        ("**{{ name|upper }}**", "<p><strong>ANN</strong></p>"),
        ("{% if name %}\n\nyes\n\n{% endif %}", "<p>yes</p>"),
        ("a {# comment #}b", "<p>a b</p>"),
        ("{# comment #}", ""),
        ("Hi {{ html }}", "<p>Hi &lt;b&gt;</p>"),
        ("\\{\\{ name \\}\\}", "<p>&#123;&#123; name &#125;&#125;</p>"),
        ("&#123;% if %}", "<p>&#123;% if %&#125;</p>"),
        ("djmdtag0z {{ name }}", "<p>djmdtag0z ann</p>"),
        (
            '<div class="{% if name %}on{% endif %}">\n\n**b**\n\n</div>',
            '<div class="on">\n<p><strong>b</strong></p>\n</div>',
        ),
        ("<!--\n{% if name %}\n{% endif %}\n-->\nhi", "<!--\n\n\n-->\n<p>hi</p>"),
    ],
)
def test_django_tags(text, expected):
    assert render(text, {"name": "ann", "html": "<b>"}) == expected


def test_escaped_pipe_in_tag():
    html = render(
        "| a |\n|---|\n| {{ name\\|upper }} |\n\n```\n{{ name\\|upper }}\n```", {"name": "ann"}
    )

    assert "<td>ANN</td>" in html
    assert "name\\|upper" in html


def test_filter_in_table():
    assert "<td>ANN</td><td>z</td>" in render(
        "| a | b |\n|---|---|\n| {{ name|upper }} | z |", {"name": "ann"}
    )


def test_loop_around_list():
    html = render("{% for x in xs %}\n- i{{ x }}\n{% endfor %}", {"xs": [1, 2]})

    assert re.sub(r"\s", "", html) == "<ul><li>i1</li></ul><ul><li>i2</li></ul>"


@pytest.mark.parametrize(
    "text",
    [
        "`{{ name }} {% bad %}`",
        "```\n{{ name }}\n{% bad %}\n```",
        "```python\n{{ name }}\n{% bad %}\n```",
        "```html\n{{ name }}\n{% bad %}\n```",
        "```nonsense\n{{ name }}\n{% bad %}\n```",
        "    {{ name }}\n    {% bad %}",
    ],
)
def test_tags_in_code_are_literal(text):
    html = render(text, {"name": "ann"})
    displayed = re.sub(r"<[^>]+>", "", html).replace("&#123;", "{").replace("&#125;", "}")

    assert "ann" not in html
    assert displayed.split() == ["{{", "name", "}}", "{%", "bad", "%}"]


def test_django_tags_disabled():
    assert (
        render("{{ name }} {% bad %}", {"name": "ann"}, django_tags=False)
        == "<p>{{ name }} {% bad %}</p>"
    )


def test_highlighting():
    assert '<div class="highlight">' in render("```python\nx = 1\n```")
    assert (
        render("```nonsense\n<b>\n```")
        == '<pre><code class="language-nonsense">&lt;b&gt;\n</code></pre>'
    )


def test_code_css_class():
    content, _ = convert_markdown("```python\nx = 1\n```", code_css_class="codehilite")

    assert content.startswith('<div class="codehilite"><pre>')


def test_alert():
    assert render("> [!NOTE]\n> hi") == (
        '<blockquote class="markdown-alert markdown-alert-note">\n'
        '<p class="markdown-alert-title">Note</p>\n<p>hi</p>\n</blockquote>'
    )


@pytest.mark.parametrize(
    ("text", "ids"),
    [
        ("# Héllo *big* world", ["hello-big-world"]),
        ("## T ##", ["t"]),
        ("One\ntwo\n---", ["one-two"]),
        ("## T\n\n## T\n\n## T", ["t", "t-1", "t-2"]),
        ("## T\n\n## Other {#t}", ["t-1", "t"]),
        ("## T {.big}", ["t"]),
        ("> ## T\n\n- # U", ["t", "u"]),
        ("## 🎉", ["section"]),
        ("## Hi {{ name }}", ["hi-name"]),
        ("# {{ title }}", ["title"]),
        ("```\n# not a heading\n```", []),
        ("## T\r\n\r\n## U\r\n", ["t", "u"]),
    ],
)
def test_heading_ids(text, ids):
    content, toc = convert_markdown(text)

    assert re.findall(r'<h\d id="([^"]+)"', content) == ids
    assert re.findall(r'href="#([^"]+)"', toc) == ids
    assert "{#" not in content


def test_toc_nesting():
    _, toc = convert_markdown("## A\n\n### B\n\n#### C\n\n## D & `{{ x }}`\n\n# E")

    assert toc == (
        '<ul><li><a href="#a">A</a><ul><li><a href="#b">B</a><ul><li><a href="#c">C</a></li></ul></li></ul></li>'
        '<li><a href="#d-x">D &amp; <code>&#123;&#123; x &#125;&#125;</code></a></li>'
        '<li><a href="#e">E</a></li></ul>'
    )


def test_toc_skipped_levels():
    _, toc = convert_markdown("# A\n\n### B\n\n## C\n\n# D")

    assert toc.count("<ul>") == toc.count("</ul>")
    assert toc.count("<li>") == toc.count("</li>") == 4


@pytest.mark.parametrize(
    ("text", "href"),
    [
        ("[[setup]]", "/docs/setup/"),
        ("[[a/setup.md#x|S]]", "/docs/a/setup/#x"),
        ("[[index|S]]", "/docs/"),
        ("[[My Page]]", "/docs/My%20Page/"),
        ("[[https://example.com|S]]", "https://example.com"),
        ("| a |\n|---|\n| [[setup]] |", "/docs/setup/"),
    ],
)
def test_wikilinks(text, href):
    content, _ = convert_markdown(text, extensions=frozenset(["wikilinks"]), root_url="/docs/")

    assert f'<a href="{href}">' in content


def test_wikilinks_are_off_by_default():
    assert convert_markdown("[[setup]]")[0] == "<p>[[setup]]</p>\n"


def test_unknown_extension():
    with pytest.raises(ImproperlyConfigured, match="emoji"):
        convert_markdown("", extensions=["emoji"])

    with pytest.raises(ImproperlyConfigured, match="emoji"):
        validate_extensions(["emoji"])


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("See https://a.com/x_y_z.", 'See <a href="https://a.com/x_y_z">https://a.com/x_y_z</a>.'),
        ("(https://a.com/b_(c))", '(<a href="https://a.com/b_(c)">https://a.com/b_(c)</a>)'),
        ("**https://a.com**", '<strong><a href="https://a.com">https://a.com</a></strong>'),
        ("https://a.com/_b_/c", '<a href="https://a.com/_b_/c">https://a.com/_b_/c</a>'),
        ("é https://a.com/é", '<a href="https://a.com/%C3%A9">https://a.com/é</a>'),
        (
            "https://a.com https://b.com",
            '<a href="https://a.com">https://a.com</a> <a href="https://b.com">',
        ),
        ("https://a.com/?x=1&y=2", '<a href="https://a.com/?x=1&amp;y=2">'),
        ("| a |\n|---|\n|https://a.com|", '<td><a href="https://a.com">https://a.com</a></td>'),
        ("## https://a.com", '<h2 id="httpsacom"><a href="https://a.com">https://a.com</a></h2>'),
        ("https://a.com/{{ name }}", '<a href="https://a.com/ann">https://a.com/ann</a>'),
        (
            "{% if name %}https://a.com{% endif %}",
            '<p><a href="https://a.com">https://a.com</a></p>',
        ),
        # Not links
        ("`https://a.com`", "<p><code>https://a.com</code></p>"),
        ("```\nhttps://a.com\n```", "<pre><code>https://a.com\n</code></pre>"),
        ("    https://a.com", "<pre><code>https://a.com</code></pre>"),
        ("[x https://a.com](/b)", '<p><a href="/b">x https://a.com</a></p>'),
        ('<a href="/b">https://a.com</a>', '<p><a href="/b">https://a.com</a></p>'),
        ("<https://a.com>", '<p><a href="https://a.com">https://a.com</a></p>'),
        ("xhttps://a.com https://", "<p>xhttps://a.com https://</p>"),
    ],
)
def test_bare_urls(text, expected):
    assert expected in render(text, {"name": "ann"})


@pytest.mark.parametrize(
    ("link", "href"),
    [
        ("usage.md", "/docs/guides/usage/"),
        ("./usage.md#tips", "/docs/guides/usage/#tips"),
        ("../install.md?a=1", "/docs/install/?a=1"),
        ("index.md", "/docs/guides/"),
        ("../index.md", "/docs/"),
        ("<my page.md>", "/docs/guides/my%20page/"),
        # Not changed
        ("../../README.md", "../../README.md"),
        ("/usage.md", "/usage.md"),
        ("https://a.com/usage.md", "https://a.com/usage.md"),
        ("usage.mdx", "usage.mdx"),
        ("{{ name }}.md", "{{ name }}.md"),
    ],
)
def test_markdown_links(link, href):
    content, _ = convert_markdown(f"[a]({link})", root_url="/docs/", source_path="guides/setup.md")

    assert content == f'<p><a href="{href}">a</a></p>\n'


def test_markdown_reference_links():
    content, _ = convert_markdown(
        "[a][b]\n\n[b]: usage.md", root_url="/docs/", source_path="index.md"
    )

    assert 'href="/docs/usage/"' in content


def test_markdown_links_without_a_folder():
    assert 'href="usage.md"' in convert_markdown("[a](usage.md)")[0]
