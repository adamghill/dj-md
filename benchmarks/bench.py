"""Time converting, serving and listing pages: `just bench`."""

import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

import django
from django.conf import settings

settings.configure(SECRET_KEY="bench", INSTALLED_APPS=["dj_md"])
django.setup()

from dj_md import MarkdownFolder
from dj_md.renderer import convert_markdown

PAGES = 100


def median_ms(function, repeat=50):
    function()
    times = []

    for _ in range(repeat):
        start = time.perf_counter()
        function()
        times.append((time.perf_counter() - start) * 1000)

    return statistics.median(times)


def main():
    text = (ROOT / "README.md").read_text()

    with tempfile.TemporaryDirectory() as directory:
        for i in range(PAGES):
            Path(directory, f"{i}.md").write_text(
                f"---\ntitle: Page {i}\ndate: 2026-01-01\n---\n{text}"
            )

        folder = MarkdownFolder(Path(directory))

        print(f"convert README.md: {median_ms(lambda: convert_markdown(text)):.2f} ms")
        print(f"list {PAGES} pages: {median_ms(lambda: folder.pages(order_by='-date')):.2f} ms")


if __name__ == "__main__":
    main()
