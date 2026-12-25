"""Hide Django template syntax from the Markdown parser, then put it back.

A Markdown parser escapes the quotes in `{% url "home" %}` and splits a table cell on the pipe in
`{{ name|upper }}`. Swapping each tag for an alphanumeric placeholder first avoids both problems.
"""

import re
from html import escape

from django.template.base import tag_re

CODE_RE = re.compile(r"(<code[^>]*>)(.*?)(</code>)", re.DOTALL)


def escape_braces(html: str) -> str:
    """Stop Django from treating anything in `html` as template syntax."""

    return html.replace("{", "&#123;").replace("}", "&#125;")


class Placeholders:
    def __init__(self, text: str):
        self.tags: list[str] = []

        self.prefix = "djmdtag"
        while self.prefix in text:
            self.prefix += "x"

        self._inline_re = re.compile(rf"{self.prefix}(\d+)z")
        # Tags on their own line are masked as `<?placeholder?>`, which is escaped inside of code
        self._any_re = re.compile(rf"(?:<\?|&lt;\?)?{self.prefix}(\d+)z(?:\?>|\?&gt;)?")

    def _add(self, tag: str) -> str:
        self.tags.append(tag)

        return f"{self.prefix}{len(self.tags) - 1}z"

    def mask(self, text: str) -> str:
        return "\n".join(self._mask_line(line) for line in text.split("\n"))

    def _mask_line(self, line: str) -> str:
        stripped = line.strip()

        # Lines with only block tags or comments become an HTML block so that they are not wrapped in a
        # `<p>` or absorbed by a list. The indentation is kept because it is significant in Markdown.
        if stripped.startswith(("{%", "{#")) and not tag_re.sub("", stripped).strip():
            indent = line[: len(line) - len(line.lstrip())]

            return f"{indent}<?{self._add(stripped)}?>"

        return str(tag_re.sub(lambda match: self._add(match[0]), line))

    def before_block_tag(self, text: str) -> str:
        """The text up to the first `{% %}` or `{# #}`; variables are kept."""

        for match in self._inline_re.finditer(text):
            if not self.tags[int(match[1])].startswith("{{"):
                return text[: match.start()]

        return text

    def remove(self, text: str) -> str:
        return self._inline_re.sub("", text)

    def restore(self, text: str) -> str:
        """Put the original source back, e.g. before highlighting a code block."""

        return self._any_re.sub(lambda match: self.tags[int(match[1])], text)

    def restore_html(self, html: str) -> str:
        """Put tags back into rendered HTML; tags inside of `<code>` are displayed instead of executed."""

        # Every tag in the source is masked, so any that are here now were deliberately escaped by
        # the author, e.g. `\{\{ name \}\}`
        html = tag_re.sub(lambda match: escape_braces(match[0]), html)

        def _restore_code(match: re.Match) -> str:
            code = self._any_re.sub(
                lambda tag: escape_braces(escape(self.tags[int(tag[1])])), match[2]
            )

            return f"{match[1]}{code}{match[3]}"

        def _restore_tag(match: re.Match) -> str:
            # GitHub needs the pipe in `{{ name\\|upper }}` to be escaped in a table; Django doesn't allow it
            return self.tags[int(match[1])].replace("\\|", "|")

        return self._any_re.sub(_restore_tag, CODE_RE.sub(_restore_code, html))
