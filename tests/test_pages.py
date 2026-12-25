import pytest
import yaml
from django.core.exceptions import ImproperlyConfigured
from django.template import Context, Template, TemplateDoesNotExist, TemplateSyntaxError
from django.urls import include, path, reverse

from dj_md import MarkdownFolder, markdown_urls
from tests.settings import BASE_DIR


def get(client, url, status=200):
    response = client.get(url)
    assert response.status_code == status

    return response.content.decode()


def test_index(client):
    html = get(client, "/docs/")

    assert "<title>Docs home</title>" in html
    assert '<h1 id="welcome-to-requestpath">Welcome to /docs/</h1>' in html
    assert '<a href="/docs/guides/setup/">Setup</a> How to start' in html
    assert html.index("/docs/guides/usage/") < html.index("/docs/guides/setup/")
    assert "Secret" not in html


def test_page(client):
    html = get(client, reverse("docs", kwargs={"slug": "guides/setup"}))

    assert '<a href="/docs/">home</a>' in html
    assert '<a href="/docs/guides/usage/#tips">' in html


def test_directory_index(client):
    assert "Guides index" in get(client, "/docs/guides/")


def test_frontmatter_template(client):
    assert 'CUSTOM Usage <ul><li><a href="#tips">' in get(client, "/docs/guides/usage/")


def test_missing_slash_redirects(client):
    assert client.get("/docs/guides/setup").headers["Location"] == "/docs/guides/setup/"


def test_django_tags_disabled(client):
    assert "Welcome to {{ request.path }}" in get(client, "/plain/")


@pytest.mark.parametrize(
    "path",
    [
        "nope",
        "index",
        "guides/index",
        ".hidden",
        "../outside",
        "%2e%2e/outside",
        "guides//setup",
        "a%00b",
        "x" * 5000,
    ],
)
def test_not_found(client, path):
    get(client, f"/docs/{path}/", status=404)


def test_symlink_outside_of_directory(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "secret.md").write_text("secret")
    (tmp_path / "docs" / "link.md").symlink_to(tmp_path / "secret.md")
    folder = MarkdownFolder(tmp_path / "docs")

    assert folder.get("link") is None
    assert folder.pages() == []


def test_drafts_are_only_visible_in_debug(client, settings):
    get(client, "/docs/guides/wip/", status=404)

    settings.DEBUG = True

    assert "shh" in get(client, "/docs/guides/wip/")
    assert "Secret" in get(client, "/docs/")


def test_changed_file_is_reloaded(tmp_path):
    (tmp_path / "a.md").write_text("one")
    folder = MarkdownFolder(tmp_path)
    assert folder.get("a").body == "one"

    (tmp_path / "a.md").write_text("two")
    assert folder.get("a").body == "two"


def test_order_by_mixed_values(tmp_path):
    for name, value in {"a": "10", "b": "9", "c": "2026-01-01", "d": None}.items():
        (tmp_path / f"{name}.md").write_text(f"---\nkey: {value}\n---\n" if value else "")

    folder = MarkdownFolder(tmp_path)

    assert [page.slug for page in folder.pages(order_by="key")] == ["d", "b", "a", "c"]
    assert [page.slug for page in folder.pages(order_by="-key")] == ["c", "a", "b", "d"]


def test_pages_missing_directory():
    with pytest.raises(FileNotFoundError):
        MarkdownFolder(BASE_DIR / "docs").pages("nope")


def test_invalid_frontmatter_names_the_file(tmp_path):
    (tmp_path / "bad.md").write_text("---\na: [\n---\n")

    with pytest.raises(yaml.YAMLError) as e:
        MarkdownFolder(tmp_path).get("bad")

    assert "bad.md" in e.value.__notes__[0]


def test_missing_directory():
    with pytest.raises(ImproperlyConfigured):
        markdown_urls(BASE_DIR / "nope")


def render(source, **context):
    return Template("{% load md %}" + source).render(Context(context)).strip()


def test_include_md():
    html = render('{% include_md "snippets/pricing.md" %}|{{ plan }}', user="<ann>")

    assert (
        html
        == "<p><strong>Free</strong> for &lt;ann&gt;, use <code>&#123;&#123; plan &#125;&#125;</code></p>\n|"
    )


def test_include_md_kwargs_override_frontmatter():
    assert "<strong>Pro</strong>" in render('{% include_md "snippets/pricing.md" plan="Pro" %}')


def test_include_md_missing():
    with pytest.raises(TemplateDoesNotExist):
        render('{% include_md "nope.md" %}')


def test_md_pages_with_folder():
    folder = MarkdownFolder(BASE_DIR / "docs", root_url="/d/")

    assert (
        render('{% md_pages "guides" folder=folder as p %}{{ p.0.url }}', folder=folder)
        == "/d/guides/setup/"
    )


def test_md_pages_without_folder():
    with pytest.raises(TemplateSyntaxError, match="folder"):
        render("{% md_pages as p %}")


@pytest.fixture
def no_append_slash(settings, tmp_path):
    settings.APPEND_SLASH = False
    (tmp_path / "guides").mkdir()
    (tmp_path / "index.md").write_text("[setup](guides/setup.md)")
    (tmp_path / "guides" / "index.md").write_text("[setup](setup.md)")
    (tmp_path / "guides" / "setup.md").write_text("[home](../index.md) {{ page.url }}")

    settings.ROOT_URLCONF = (path("docs/", include(markdown_urls(tmp_path, name="docs"))),)


def test_append_slash_disabled(client, no_append_slash):
    assert reverse("docs", kwargs={"slug": "guides/setup"}) == "/docs/guides/setup"
    assert 'href="/docs/guides/setup"' in get(client, "/docs/")
    assert 'href="/docs/guides/setup"' in get(client, "/docs/guides")

    html = get(client, "/docs/guides/setup")
    assert 'href="/docs/"' in html
    assert "/docs/guides/setup</p>" in html

    get(client, "/docs/guides/setup/", status=404)


def test_markdown_link(client):
    assert '<a href="/docs/guides/setup/#install">' in get(client, "/docs/guides/usage/")
