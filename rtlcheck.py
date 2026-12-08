#!/usr/bin/env python3
"""rtlcheck: find what breaks when a web app is switched to Arabic (right-to-left).

Scans CSS/SCSS, HTML/Jinja, JSX/TSX/Vue/Svelte for RTL blockers and prints a report
with the logical (direction-aware) replacement for each one. Optional --fix-css writes
a converted copy of every CSS file (original untouched) with physical properties
mapped to logical ones.

Standard library only, read-only by default. Usage:
  python3 rtlcheck.py PATH [--fix-css OUT_DIR] [--json]
Exit code: 0 no findings, 1 findings, 2 usage error.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

CSS_EXT = {".css", ".scss", ".sass", ".less"}
MARKUP_EXT = {".html", ".htm", ".jinja", ".j2", ".jsx", ".tsx", ".vue", ".svelte", ".astro"}
SKIP_DIRS = {"node_modules", ".git", "dist", "build", ".next", "vendor", "__pycache__"}

# physical CSS property -> logical property
CSS_PROPS = {
    "margin-left": "margin-inline-start", "margin-right": "margin-inline-end",
    "padding-left": "padding-inline-start", "padding-right": "padding-inline-end",
    "border-left": "border-inline-start", "border-right": "border-inline-end",
    "border-left-width": "border-inline-start-width", "border-right-width": "border-inline-end-width",
    "border-left-color": "border-inline-start-color", "border-right-color": "border-inline-end-color",
    "border-left-style": "border-inline-start-style", "border-right-style": "border-inline-end-style",
    "border-top-left-radius": "border-start-start-radius", "border-top-right-radius": "border-start-end-radius",
    "border-bottom-left-radius": "border-end-start-radius", "border-bottom-right-radius": "border-end-end-radius",
    "left": "inset-inline-start", "right": "inset-inline-end",
}
CSS_VALUES = [  # (property regex, physical value, logical value)
    (r"text-align", "left", "start"), (r"text-align", "right", "end"),
    (r"float", "left", "inline-start"), (r"float", "right", "inline-end"),
    (r"clear", "left", "inline-start"), (r"clear", "right", "inline-end"),
]
PROP_RE = re.compile(r"(?<![\w-])(" + "|".join(sorted(map(re.escape, CSS_PROPS), key=len, reverse=True)) + r")\s*:")
VALUE_RE = [(re.compile(rf"(?<![\w-])({p})\s*:\s*{v}\b"), p, v, nv) for p, v, nv in CSS_VALUES]
TRANSLATE_X = re.compile(r"translateX\(\s*-?[\d.]+")
DIR_ICONS = re.compile(r"(arrow[-_]?(left|right)|chevron[-_]?(left|right)|caret[-_]?(left|right)|[←→‹›«»])", re.I)

# Tailwind physical utilities -> logical
TW = [
    (r"\bml-", "ms-"), (r"\bmr-", "me-"), (r"\bpl-", "ps-"), (r"\bpr-", "pe-"),
    (r"\bleft-", "start-"), (r"\bright-", "end-"), (r"\btext-left\b", "text-start"), (r"\btext-right\b", "text-end"),
    (r"\brounded-l\b|\brounded-l-", "rounded-s"), (r"\brounded-r\b|\brounded-r-", "rounded-e"),
    (r"\bborder-l\b|\bborder-l-", "border-s"), (r"\bborder-r\b|\bborder-r-", "border-e"),
    (r"\bfloat-left\b", "float-start"), (r"\bfloat-right\b", "float-end"), (r"\bspace-x-", "space-x- + rtl:space-x-reverse"),
]
TW_RE = [(re.compile(rf"(?:class(?:Name)?\s*=\s*[\"'{{`][^\"'`]*?)({p})"), p, r) for p, r in TW]
HTML_TAG = re.compile(r"<html\b[^>]*>", re.I)
BIDI_RISK = re.compile(r"[\u0600-\u06FF][^<>\n]*?(\d+\s*[A-Za-z]{1,4}\b|[A-Za-z]+\s*[\d(\-]|\([A-Za-z])")
VISIBLE_TEXT = re.compile(r">\s*([A-Za-z][A-Za-z ,.'!?-]{3,})\s*<")


def iter_files(root: Path):
    if root.is_file():
        yield root
        return
    for p in sorted(root.rglob("*")):
        if p.is_file() and not (set(p.parts) & SKIP_DIRS) and p.suffix.lower() in CSS_EXT | MARKUP_EXT:
            yield p


def scan_css(path: Path, text: str, out: list):
    for n, line in enumerate(text.splitlines(), 1):
        for m in PROP_RE.finditer(line):
            out.append(dict(file=str(path), line=n, kind="css-physical-property", found=m.group(1),
                            fix=CSS_PROPS[m.group(1)], severity="high"))
        for rx, p, v, nv in VALUE_RE:
            if rx.search(line):
                out.append(dict(file=str(path), line=n, kind="css-physical-value", found=f"{p}: {v}",
                                fix=f"{p}: {nv}", severity="high"))
        if TRANSLATE_X.search(line):
            out.append(dict(file=str(path), line=n, kind="css-transform", found="translateX(...)",
                            fix="flip the sign under [dir=rtl] or use a logical offset", severity="medium"))
        if re.search(r"(margin|padding|inset)\s*:\s*\S+\s+\S+\s+\S+\s+\S+", line) and not re.search(r"(\S+)\s+\1\s+\1\s+\1", line):
            m = re.search(r"(margin|padding|inset)\s*:\s*([^;]+)", line)
            vals = m.group(2).split() if m else []
            if len(vals) == 4 and vals[1] != vals[3]:
                out.append(dict(file=str(path), line=n, kind="css-4-value-shorthand", found=m.group(0).strip(),
                                fix="left and right differ: split into *-block and *-inline-start/end", severity="medium"))


def scan_markup(path: Path, text: str, out: list):
    m = HTML_TAG.search(text)
    if m and "dir=" not in m.group(0).lower():
        out.append(dict(file=str(path), line=text[:m.start()].count("\n") + 1, kind="html-no-dir", found=m.group(0),
                        fix='set lang="ar" dir="rtl" from the active locale', severity="high"))
    strings = 0
    for n, line in enumerate(text.splitlines(), 1):
        for rx, p, r in TW_RE:
            if rx.search(line):
                out.append(dict(file=str(path), line=n, kind="tailwind-physical", found=p.strip("\\b"), fix=r, severity="high"))
        if DIR_ICONS.search(line):
            out.append(dict(file=str(path), line=n, kind="directional-icon", found=DIR_ICONS.search(line).group(0),
                            fix="mirror under RTL (e.g. rtl:rotate-180 or [dir=rtl] .icon{transform:scaleX(-1)})", severity="medium"))
        if re.search(r"style\s*=\s*[\"'{][^\"'}]*(margin-left|margin-right|padding-left|padding-right|text-align:\s*(left|right))", line):
            out.append(dict(file=str(path), line=n, kind="inline-style-physical", found="inline style", fix="move to logical CSS", severity="high"))
        if BIDI_RISK.search(line) and "<bdi" not in line:
            out.append(dict(file=str(path), line=n, kind="bidi-mixed-run", found=BIDI_RISK.search(line).group(0)[-24:],
                            fix="Latin run with numbers/brackets inside Arabic text: wrap in <bdi> or rewrite in Arabic (e.g. '3 PM' -> '3 مساءً')", severity="medium"))
        if "{%" not in line and "{{" not in line or ">" in line:
            strings += len([s for s in VISIBLE_TEXT.findall(line) if "{{" not in s])
    if strings:
        out.append(dict(file=str(path), line=0, kind="hard-coded-strings", found=f"{strings} visible English strings",
                        fix="extract to a translation catalog (i18n keys)", severity="info"))


def fix_css(text: str) -> str:
    text = PROP_RE.sub(lambda m: CSS_PROPS[m.group(1)] + ":", text)
    for rx, p, v, nv in VALUE_RE:
        text = rx.sub(lambda m, nv=nv: f"{m.group(1)}: {nv}", text)
    return text


def main(argv):
    if not argv or argv[0] in {"-h", "--help"}:
        print(__doc__)
        return 2
    root = Path(argv[0])
    fix_out = Path(argv[argv.index("--fix-css") + 1]) if "--fix-css" in argv else None
    findings: list = []
    for f in iter_files(root):
        text = f.read_text(encoding="utf-8", errors="replace")
        if f.suffix.lower() in CSS_EXT:
            scan_css(f, text, findings)
            if fix_out:
                dest = fix_out / (f.relative_to(root) if root.is_dir() else f.name)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(fix_css(text), encoding="utf-8")
        else:
            scan_markup(f, text, findings)
    if "--json" in argv:
        print(json.dumps(findings, indent=1))
    else:
        by = {}
        for x in findings:
            by[x["kind"]] = by.get(x["kind"], 0) + 1
        print(f"rtlcheck: {len(findings)} findings in {root}")
        for k, v in sorted(by.items(), key=lambda kv: -kv[1]):
            print(f"  {k}: {v}")
        print()
        for x in findings:
            loc = f"{x['file']}:{x['line']}" if x["line"] else x["file"]
            print(f"[{x['severity']}] {loc}  {x['found']}  ->  {x['fix']}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
