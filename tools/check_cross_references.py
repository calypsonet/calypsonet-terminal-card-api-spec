#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Check that every cross-reference of ``index.adoc`` resolves to a live anchor.

This specification is held together by its cross-references: a type table cites
its supertype, an operation cites the errors it raises, the prose cites the
section that describes a lifecycle. A reference whose target does not exist
renders as a link that goes nowhere, and nothing else reports it -- the build
succeeds, and Asciidoctor emits no diagnostic for it, not even under
``--failure-level=WARN``. The defect therefore survives until a reader clicks the
link.

The silent case that motivated this tool is worse than a typo. Two block anchors
stacked above the same title::

    [[sec_observation_lifecycle]]
    [[sec_smartcard_lifecycle]]
    === SmartCard lifecycle

``id`` is a single-valued block attribute, so the *last* anchor wins and the
earlier one is dropped. The dropped anchor is still present in the source, so a
check that merely looks for ``[[name]]`` in the file declares it defined, while
the rendered document has no such target. Every reference to it is dead. This
tool reproduces the rule instead of trusting the text.

What it models, and nothing more -- these are the only two anchor forms and the
only two reference forms this specification uses:

* ``[[id]]`` alone on its line is a *block anchor*: it attaches to the block that
  follows, and is **dropped** when the next line is another block anchor. A blank
  line after it is harmless: the anchor still yields a target.
* ``[[id]]`` within a line of text or a table cell is an *inline anchor*: it
  always yields a target. The entries of *References and Resources* take this
  form.
* ``<<id>>`` and ``<<id,text>>`` are references.

Literal blocks and inline literal spans are masked before matching, so a sample
of AsciiDoc shown as an example is never taken for markup -- the same precaution
``check_us_spelling.py`` takes for prose. Files pulled in by ``include::`` are not
read: they hold PlantUML diagrams, which carry no anchor, and their own ``<<...>>``
stereotypes would otherwise be misread as references.

An anchor that no reference cites is **not** reported: an anchor is also a stable
address for a link from outside this document, and reporting those would bury the
findings that matter.

Usage, from anywhere in the repository::

    python tools/check_cross_references.py          # report, exit code 1 on a finding
    python tools/check_cross_references.py --check  # same; accepted for symmetry
    python tools/check_cross_references.py PATH     # check another AsciiDoc file

``index.adoc`` of this repository is the default, which is what the hook and the
workflow rely on. A path is accepted because the rule this tool reproduces is the
renderer's, not this document's: any AsciiDoc file written with these anchor forms
is checked the same way, and a related document kept outside a specification
repository would otherwise need a copy named ``index.adoc`` to be checked at all.

There is nothing to rewrite automatically: where a missing target should be
placed is a question about the text, not about its form.

The pre-commit hook of this repository runs this check; see ``.githooks/pre-commit``.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

_BLOCK_ANCHOR = re.compile(r"^\[\[([A-Za-z0-9_:.-]+)\]\]$")
_INLINE_ANCHOR = re.compile(r"\[\[([A-Za-z0-9_:.-]+)\]\]")
_REFERENCE = re.compile(r"<<([A-Za-z0-9_:.-]+)\s*[,>]")

# Delimiters of the blocks whose content AsciiDoc does not interpret.
_LITERAL_DELIMITER = re.compile(r"^(-{4,}|\.{4,}|\+{4,})$")

# Inline spans whose content AsciiDoc does not interpret.
_LITERAL_SPANS = (
    re.compile(r"\+\+\+.+?\+\+\+", re.S),
    re.compile(r"`\+.+?\+`", re.S),
)


def _masked(text: str) -> str:
    """Return *text* with literal blocks and literal spans blanked.

    Every replaced character becomes a space and every newline is kept, so line
    numbers and column positions are those of the source.
    """
    for pattern in _LITERAL_SPANS:
        text = pattern.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)
    lines = text.split("\n")
    inside = False
    for index, line in enumerate(lines):
        if _LITERAL_DELIMITER.match(line.strip()):
            inside = not inside
            continue
        if inside:
            lines[index] = " " * len(line)
    return "\n".join(lines)


def _anchors(lines: list[str]) -> tuple[dict[str, int], list[tuple[str, int, int]], list[tuple[str, int]]]:
    """Return the live anchors, the dropped ones, and the duplicated ones.

    A live anchor maps its name to the line that defines it. A dropped anchor
    carries the line it sits on and the line of the block anchor that displaced
    it. A duplicated anchor carries the line of its second definition.
    """
    live: dict[str, int] = {}
    dropped: list[tuple[str, int, int]] = []
    duplicated: list[tuple[str, int]] = []
    for index, line in enumerate(lines):
        block = _BLOCK_ANCHOR.match(line.strip())
        if block:
            following = lines[index + 1].strip() if index + 1 < len(lines) else ""
            if _BLOCK_ANCHOR.match(following):
                dropped.append((block.group(1), index + 1, index + 2))
                continue
            names = [block.group(1)]
        else:
            names = _INLINE_ANCHOR.findall(line)
        for name in names:
            if name in live:
                duplicated.append((name, index + 1))
            else:
                live[name] = index + 1
    return live, dropped, duplicated


def _references(lines: list[str]) -> list[tuple[str, int]]:
    found = []
    for index, line in enumerate(lines):
        for match in _REFERENCE.finditer(line):
            found.append((match.group(1), index + 1))
    return found


def main(argv: list[str]) -> int:
    given = [argument for argument in argv[1:] if not argument.startswith("--")]
    if len(given) > 1:
        print("usage: check_cross_references.py [--check] [PATH]", file=sys.stderr)
        return 1
    if given:
        path, label = Path(given[0]), given[0]
    else:
        path, label = Path(__file__).resolve().parent.parent / "index.adoc", "index.adoc"
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            text = handle.read()
    except OSError as error:
        print(f"{label}: cannot be read: {error.strerror}", file=sys.stderr)
        return 1
    lines = _masked(text.replace("\r\n", "\n")).split("\n")

    live, dropped, duplicated = _anchors(lines)
    dropped_names = {name for name, _, _ in dropped}
    findings = 0

    for name, line, displaced_by in dropped:
        print(
            f"{label}:{line}: anchor [[{name}]] is dropped: "
            f"the block anchor on line {displaced_by} takes the id of the block that follows"
        )
        findings += 1

    for name, line in duplicated:
        print(f"{label}:{line}: anchor [[{name}]] is already defined on line {live[name]}")
        findings += 1

    for name, line in _references(lines):
        if name in live:
            continue
        if name in dropped_names:
            print(f"{label}:{line}: <<{name}>> points to an anchor that is dropped, see above")
        else:
            print(f"{label}:{line}: <<{name}>> points to an anchor this document does not define")
        findings += 1

    if not findings:
        print(f"{label} ok -- {len(live)} anchors, {len(_references(lines))} references, all resolved")
        return 0

    print(
        f"\n{findings} unresolved cross-reference(s) or dropped anchor(s); "
        f"the rendered document would carry a link that goes nowhere.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
