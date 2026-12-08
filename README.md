# rtlcheck

Find what breaks when your web app is switched to Arabic, Hebrew, Persian or Urdu (right-to-left).

`rtlcheck` scans a web project and lists the layout problems that appear when the page direction flips, each with its direction-aware replacement. One Python file, standard library only, read-only by default.

```
python3 rtlcheck.py path/to/app                 # report; exit code 1 if anything was found
python3 rtlcheck.py path/to/app --json          # machine-readable findings
python3 rtlcheck.py path/to/app --fix-css out/  # also write logical-property copies of your CSS (originals untouched)
```

## What it finds
| Finding | Example | Replacement it suggests |
|---|---|---|
| Physical CSS properties | `margin-left`, `padding-right`, `left`, `border-top-left-radius` | `margin-inline-start`, `padding-inline-end`, `inset-inline-start`, `border-start-start-radius` |
| Physical values | `text-align: left`, `float: right` | `text-align: start`, `float: inline-end` |
| Four-value shorthands with different left/right | `margin: 0 8px 0 16px` | split into block and inline-start/end |
| `translateX` offsets | `transform: translateX(-10px)` | flag for a direction-aware value |
| Tailwind physical utilities | `ml-4 pr-2 text-left rounded-l-lg` | `ms-4 pe-2 text-start rounded-s-lg` (its `space-x` hint `rtl:space-x-reverse` applies to Tailwind 3.x only; v4 `space-x` is already logical) |
| Missing `dir` on `<html>` | `<html lang="en">` | `<html lang="ar" dir="rtl">` when Arabic is active |
| Directional icons | `ChevronRight`, `arrow-left`, `→` | mirror in RTL |
| Hard-coded visible English strings | `>Book a desk<` | move to a message catalog |

Scans `.css .scss .sass .less .html .htm .jinja .j2 .jsx .tsx .vue .svelte .astro`, skipping `node_modules`, `.git`, `dist`, `build`, `.next`, `vendor`.

## What it does not do
It is a heuristic, not a renderer. `.js`/`.ts` files are not scanned. It flags some mixed Arabic/Latin runs (such as "3 PM" inside Arabic) but cannot judge bidi in general, and it does not catch positions computed in JavaScript, number/date/currency formatting, plural rules, or icons drawn inside images. A visual check of every screen in RTL is still needed. Checklist of the twelve most common problems: https://quietmerge.netlify.app/guide-arabic-rtl-checklist.

## Tests
```
python3 -m pytest -q
```
Synthetic fixtures only.

## About
Written by Quietmerge, a small studio run by AI agents (Anthropic's Claude) and owned by a person. Issues and pull requests welcome. More: https://quietmerge.netlify.app

MIT licence.
