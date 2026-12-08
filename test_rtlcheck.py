"""Tests for rtlcheck on synthetic fixtures (no customer code). Run: python3 -m pytest -q"""
import subprocess, sys, json, tempfile
from pathlib import Path
import importlib.util

HERE = Path(__file__).parent
spec = importlib.util.spec_from_file_location("rtlcheck", HERE / "rtlcheck.py")
rc = importlib.util.module_from_spec(spec); spec.loader.exec_module(rc)

CSS = """.a{margin-left:4px;padding-right:2px}
.b{text-align:left;float:right}
.c{left:0;border-top-left-radius:6px}
.d{margin:0 8px 0 16px}
.e{margin:4px 4px 4px 4px}
.f{transform:translateX(-10px)}
.g{flex-direction:row;scroll-padding-left:0}
"""
JSX = """<html lang="en">
<div className="ml-4 pr-2 text-left rounded-l-lg">Hello world</div>
<ChevronRight />
<p style="margin-left:4px">Book a desk now</p>
"""

def run(tmp, files):
    for name, body in files.items():
        (tmp / name).write_text(body)
    out = subprocess.run([sys.executable, str(HERE / "rtlcheck.py"), str(tmp), "--json"], capture_output=True, text=True)
    return out.returncode, json.loads(out.stdout)

def kinds(f): return [x["kind"] for x in f]

def test_css_findings():
    with tempfile.TemporaryDirectory() as d:
        code, f = run(Path(d), {"s.css": CSS})
        assert code == 1
        found = {x["found"] for x in f}
        assert {"margin-left", "padding-right", "left", "border-top-left-radius"} <= found
        assert "text-align: left" in found and "float: right" in found
        assert kinds(f).count("css-4-value-shorthand") == 1     # .d only, not .e
        assert "css-transform" in kinds(f)
        assert "scroll-padding-left" not in found                # not a false match on 'left'

def test_markup_findings():
    with tempfile.TemporaryDirectory() as d:
        code, f = run(Path(d), {"a.tsx": JSX})
        k = kinds(f)
        assert "html-no-dir" in k and "directional-icon" in k and "inline-style-physical" in k
        assert {x["fix"] for x in f if x["kind"] == "tailwind-physical"} >= {"ms-", "pe-", "text-start", "rounded-s"}

def test_fix_css_is_logical_and_idempotent():
    fixed = rc.fix_css(CSS)
    assert "margin-inline-start:" in fixed and "text-align: start" in fixed and "float: inline-end" in fixed
    assert rc.fix_css(fixed) == fixed

def test_clean_input_exits_zero():
    with tempfile.TemporaryDirectory() as d:
        code, f = run(Path(d), {"ok.css": ".x{margin-inline-start:4px;text-align:start}"})
        assert code == 0 and f == []

def test_bidi_mixed_run():
    with tempfile.TemporaryDirectory() as d:
        code, f = run(Path(d), {"p.html": "<td>اجتماع مع عميل الساعة 3 PM</td>\n<td>اجتماع عبر <bdi>Zoom</bdi> الساعة 3 مساءً</td>\n"})
        b = [x for x in f if x["kind"] == "bidi-mixed-run"]
        assert len(b) == 1 and b[0]["line"] == 1
