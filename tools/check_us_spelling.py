#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Check that ``index.adoc`` is written in American English.

This specification states its language convention in *Document Conventions*, and
no other check looks at spelling: a British form passes the diagram identity
check, the build and the renderer alike, so it only ever surfaces on a human
reread. This tool closes that gap with an explicit dictionary of British forms
and their American equivalents.

The dictionary is deliberately explicit rather than heuristic. A rule such as
"flag every ``-ise``" would fire on ``comprise`` and ``exercise``, and one such as
"flag every ``-our``" would fire on ``four`` and ``contour``; words whose British
and American forms coincide, such as ``characteristic``, ``emphasis``, ``analyses``
and ``dialogue``, are therefore absent from the tables below. A word this tool
does not know is a word it does not report: extend the tables rather than relax
them.

Identifiers are never rewritten. Inline code spans, literal blocks and URLs are
masked before matching, so a type or an attribute keeps its own spelling.

Usage, from anywhere in the repository::

    python tools/check_us_spelling.py              # rewrite the prose
    python tools/check_us_spelling.py --check      # report drift, exit code 1

The pre-commit hook of this repository runs the ``--check`` form; see
``.githooks/pre-commit``.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

# -- British -ise verbs whose American form is -ize ---------------------------
# The suffixes are the ones that cannot collide with a word spelled the same way
# on both sides of the Atlantic.
_ISE_STEMS = (
    "apologis authoris capitalis categoris centralis characteris customis emphasis finalis "
    "formalis generalis harmonis initialis itemis legitimis localis maximis memoris minimis "
    "mobilis modernis neutralis normalis optimis organis penalis prioritis publicis randomis "
    "rationalis realis recognis sanitis scrutinis serialis specialis stabilis standardis "
    "subsidis summaris symbolis synchronis systematis theoris utilis visualis"
).split()
_ISE_SUFFIXES = ("e", "es", "ed", "ing", "ation", "ations")

# ``analyses`` is the plural of ``analysis`` in American English, so the -es form
# of these two stems is left alone.
_LYSE_STEMS = ("analys", "paralys")
_LYSE_SUFFIXES = ("e", "ed", "ing")

# -- British -our nouns whose American form is -or ----------------------------
_OUR_STEMS = (
    "armour behaviour colour endeavour favour flavour harbour honour humour labour "
    "neighbour odour parlour rigour saviour splendour tumour valour vapour vigour"
).split()
_OUR_SUFFIXES = ("", "s", "ed", "ing", "al", "ally", "able", "ably", "ful", "less", "ous", "ite")

# -- Everything else, spelled out ---------------------------------------------
_PAIRS = {
    "acknowledgement": "acknowledgment", "acknowledgements": "acknowledgments",
    "ageing": "aging", "aluminium": "aluminum", "amongst": "among",
    "calibre": "caliber", "calibres": "calibers",
    "cancelled": "canceled", "cancelling": "canceling",
    "centre": "center", "centres": "centers", "centred": "centered", "centring": "centering",
    "cosy": "cozy", "defence": "defense", "defences": "defenses",
    "enquiry": "inquiry", "enquiries": "inquiries",
    "enrol": "enroll", "enrols": "enrolls",
    "fibre": "fiber", "fibres": "fibers",
    "fulfil": "fulfill", "fulfils": "fulfills", "fulfilment": "fulfillment",
    "grey": "gray", "greyed": "grayed", "greying": "graying",
    "instalment": "installment", "instalments": "installments",
    "judgement": "judgment", "judgements": "judgments",
    "kerb": "curb", "labelled": "labeled", "labelling": "labeling",
    "levelled": "leveled", "levelling": "leveling",
    "licence": "license", "licences": "licenses",
    "litre": "liter", "litres": "liters",
    "lustre": "luster", "manoeuvre": "maneuver", "manoeuvres": "maneuvers",
    "marvellous": "marvelous", "metre": "meter", "metres": "meters",
    "modelled": "modeled", "modelling": "modeling",
    "mould": "mold", "moulds": "molds",
    "offence": "offense", "offences": "offenses",
    "plough": "plow", "practise": "practice", "practises": "practices",
    "practised": "practiced", "practising": "practicing",
    "pretence": "pretense", "programme": "program", "programmes": "programs",
    "sceptic": "skeptic", "sceptical": "skeptical", "scepticism": "skepticism",
    "signalled": "signaled", "signalling": "signaling",
    "skilful": "skillful", "sombre": "somber",
    "speciality": "specialty", "specialities": "specialties",
    "spectre": "specter", "storey": "story", "storeys": "stories",
    "theatre": "theater", "travelled": "traveled", "travelling": "traveling",
    "tyre": "tire", "tyres": "tires", "whilst": "while",
}
for _stem in _ISE_STEMS:
    for _suffix in _ISE_SUFFIXES:
        _PAIRS[_stem + _suffix] = _stem[:-1] + "z" + _suffix
for _stem in _LYSE_STEMS:
    for _suffix in _LYSE_SUFFIXES:
        _PAIRS[_stem + _suffix] = _stem[:-1] + "z" + _suffix
for _stem in _OUR_STEMS:
    for _suffix in _OUR_SUFFIXES:
        _PAIRS[_stem + _suffix] = _stem[:-2] + "r" + _suffix

_WORD = re.compile(r"\b(" + "|".join(sorted(_PAIRS, key=len, reverse=True)) + r")\b", re.IGNORECASE)

# Inline code, literal blocks and URLs carry identifiers, not prose.
_MASKS = (
    re.compile(r"`[^`\n]*`"),
    re.compile(r"^(----|\.\.\.\.|\+\+\+\+)$.*?^\1$", re.M | re.S),
    re.compile(r"https?://\S+"),
)


def _case_of(sample: str, word: str) -> str:
    if sample.isupper():
        return word.upper()
    if sample[:1].isupper():
        return word[:1].upper() + word[1:]
    return word


def _masked(text: str) -> str:
    """Return *text* with every non-prose span replaced by spaces of equal length."""
    out = list(text)
    for pattern in _MASKS:
        for match in pattern.finditer(text):
            out[match.start():match.end()] = " " * (match.end() - match.start())
    return "".join(out)


def _findings(text: str) -> list[tuple[int, str, str]]:
    masked = _masked(text)
    found = []
    for match in _WORD.finditer(masked):
        british = match.group(0)
        american = _case_of(british, _PAIRS[british.lower()])
        found.append((text.count("\n", 0, match.start()) + 1, british, american))
    return found


def main(argv: list[str]) -> int:
    check = "--check" in argv[1:]
    root = Path(__file__).resolve().parent.parent
    path = root / "index.adoc"
    with path.open(encoding="utf-8", newline="") as handle:
        text = handle.read()
    found = _findings(text)
    if not found:
        print("index.adoc ok")
        return 0
    for line, british, american in found:
        print(f"index.adoc:{line}: {british} -> {american}")
    if check:
        print(f"\n{len(found)} British spelling(s); run without --check to rewrite.", file=sys.stderr)
        return 1
    masked = _masked(text)
    rewritten = []
    last = 0
    for match in _WORD.finditer(masked):
        british = match.group(0)
        rewritten.append(text[last:match.start()])
        rewritten.append(_case_of(british, _PAIRS[british.lower()]))
        last = match.end()
    rewritten.append(text[last:])
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write("".join(rewritten))
    print(f"\n{len(found)} spelling(s) rewritten.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
