# 0001: Parse Markdown with pyromark

Status: accepted

## Context

Coltrane uses mistune, but is a whole site framework. dj-md only serves and includes Markdown in an
existing project. Without a build step, listing pages and rendering them has to be fast.

Measured on 80 Markdown files (Coltrane's docs and adamghill.com) with Python 3.14 on macOS, median
time per file:

| Library | Time | Compared to mistune |
| --- | --- | --- |
| pyromark 0.10.13 | 13 µs | 98x faster |
| comrak 0.0.16 | 46 µs | 28x faster |
| cmarkgfm 2025.10.22 | 54 µs | 24x faster |
| patitas 0.7.3 | 837 µs | 1.5x faster |
| markdown-it-py 4.4.0 | 1,179 µs | 1.1x faster |
| mistune 3.4.0 | 1,264 µs | |
| Python-Markdown 3.11.5 | 2,068 µs | 1.6x slower |

markdown-it-pyrs 0.4.0 crashed on Python 3.14.

## Decision

- Parse with pyromark. It also reports the byte range of each element, which is how heading ids and
  links are added.
- Replace Django tags with placeholders before parsing. No parser handled raw tags: the best passed 4
  of 11 cases, and placeholders passed all 11 with pyromark, mistune and comrak.
- Highlight code with Pygments. pyromark's highlighter took 28 ms instead of 37 ms for 58 files, but
  has inline colors and doesn't highlight Django templates.

## Consequences

- pyromark is young and has few users, so only `renderer.py` imports it. comrak is the fallback.
- Custom Markdown syntax can't be added. Django tags cover most uses.
