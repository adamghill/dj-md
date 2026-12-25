from django.http import HttpResponse
from django.urls import include, path

from dj_md import markdown_urls
from tests.settings import BASE_DIR

urlpatterns = [
    path("home/", lambda _: HttpResponse("home"), name="home"),
    path("docs/", include(markdown_urls(BASE_DIR / "docs", name="docs", extensions=["wikilinks"]))),
    path("plain/", include(markdown_urls(BASE_DIR / "docs", name="plain", django_tags=False))),
]
