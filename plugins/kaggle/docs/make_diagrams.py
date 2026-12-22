#!/usr/bin/env python3
"""make_diagrams: draws the five infographics of the plugin's README as PNG files.

    python3 plugins/kaggle/docs/make_diagrams.py [--chrome PATH] [--only NAME ...] [--html DIR]

It writes team.png, hourly-check.png, submit.png, run-record.png and phases.png into its own
folder, wherever it is called from. Each picture is laid out by hand below as one HTML page with inline SVG
(tiles, pictograms and connectors at fixed places, 880 px wide) and then photographed by a headless Chromium
at twice that size, so a PNG is 1760 px wide. The pages are made in a temporary folder and removed. --html DIR
keeps the pages in DIR to open in a browser, and writes the PNGs there too, leaving this folder as it is. --only
NAME draws only the pictures named.

What it needs: Python 3.8 or later (standard library only) and a Chromium or Chrome. It looks for the browser
in this order: --chrome PATH, the environment variable CHROME, the newest
~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome, then chromium, chromium-browser and google-chrome on
PATH. With none it stops and says what to install. No network is used: the pages load nothing from outside.
"""
import argparse
import math
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from html import escape as esc

HERE = pathlib.Path(__file__).resolve().parent

W = 880            # a picture's natural width, in px; the PNG is twice that
SCALE = 2
FONT = "'Helvetica Neue', Helvetica, Arial, 'Liberation Sans', sans-serif"
MONO = "'SF Mono', Menlo, Consolas, 'Liberation Mono', 'DejaVu Sans Mono', monospace"
BG = "#f4f6fb"
INK = "#1c2434"
MUTED = "#56617a"
RAIL = "#c7cfde"   # a quiet line behind numbered steps

# One colour per role: strong for blocks, badges and connectors, tint for large tiles, deep for text on a tint.
ROLE = {
    "owner": {"strong": "#f2a007", "tint": "#fdebc4", "deep": "#7a4b00"},
    "master": {"strong": "#3b5bdb", "tint": "#dde5ff", "deep": "#22398f"},
    "dispatcher": {"strong": "#12a05c", "tint": "#d4f3e3", "deep": "#0b5c39"},
    "planner": {"strong": "#0c9a94", "tint": "#cdf1ee", "deep": "#07605c"},
    "work": {"strong": "#7c4ddb", "tint": "#e9e0fb", "deep": "#48238f"},
    "review": {"strong": "#e0527a", "tint": "#fce0e8", "deep": "#8f1f41"},
    "tool": {"strong": "#5b6b88", "tint": "#e4e9f2", "deep": "#364157"},
    "page": {"strong": "#9a7b4f", "tint": "#f3ecdf", "deep": "#5c4626"},
    "kaggle": {"strong": "#1493c7", "tint": "#d5eefb", "deep": "#0b5a7d"},
    "calm": {"strong": "#8a9bd4", "tint": "#e6ebfa", "deep": "#46548a"},
    "good": {"strong": "#1faa5c", "tint": "#d6f2e0", "deep": "#0b5c39"},
    "bad": {"strong": "#d9412e", "tint": "#fde3df", "deep": "#8a1f12"},
    "off": {"strong": "#8a93a6", "tint": "#e7e9ee", "deep": "#4a5265"},
}

# ---- pictograms: a 24 unit grid, stroke 2, round ends and joins ------------------------------------------------

def _gear():
    pts = []
    for k in range(8):
        a = math.radians(k * 45)
        for da, r in ((-17, 7.0), (-10, 9.6), (10, 9.6), (17, 7.0)):
            b = a + math.radians(da)
            pts.append(f"{12 + r * math.cos(b):.2f} {12 + r * math.sin(b):.2f}")
    return '<path d="M' + " L".join(pts) + ' Z"/><circle cx="12" cy="12" r="2.8"/>'


ICONS = {
    "person": '<circle cx="12" cy="8" r="4"/><path d="M4.5 20.5a7.5 7.5 0 0 1 15 0"/>',
    "compass": '<circle cx="12" cy="12" r="9"/><path d="M15.8 8.2l-2.2 5.4-5.4 2.2 2.2-5.4z"/>',
    "tray": '<path d="M4 13l2.6-7.5h10.8L20 13v5a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 18z"/>'
            '<path d="M4 13h4.6l1.4 2.5h4l1.4-2.5H20"/>',
    "gear": _gear(),
    "magnifier": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.3 15.3L20.5 20.5"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.4 2"/>',
    "document": '<path d="M7.5 3h6.5l4.5 4.5V19.5A1.5 1.5 0 0 1 17 21h-9.5A1.5 1.5 0 0 1 6 19.5v-15A1.5 1.5 0 0 1 '
                '7.5 3z"/><path d="M14 3v4.5h4.5"/><path d="M9.5 12.5h5M9.5 16.5h5"/>',
    "check": '<path d="M5 12.6l4.4 4.4L19 7.4"/>',
    "cross": '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
    "flag": '<path d="M6 21V4"/><path d="M6 4.5h12l-2.8 4 2.8 4H6"/>',
    "podium": '<path d="M9 20.5V8.5h6v12"/><path d="M3 20.5v-7h6"/><path d="M15 11.5h6v9"/><path d="M2 20.5h20"/>',
    "page": '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 17v-3M12 17v-6.5M15 17v-9.5"/>',
    "script": '<rect x="3" y="4.5" width="18" height="15" rx="2"/><path d="M7.2 9.8l3 2.4-3 2.4M12.6 14.8h4.2"/>',
    "moon": '<path d="M20 14.2A8.4 8.4 0 1 1 9.8 4a6.6 6.6 0 0 0 10.2 10.2z"/>',
    "bell": '<path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.6 2.2H4.4z"/><path d="M10 21.3h4"/>',
    "envelope": '<rect x="3" y="5.5" width="18" height="13" rx="2"/><path d="M3.6 7.2l8.4 6.3 8.4-6.3"/>',
    "hourglass": '<path d="M7 3h10M7 21h10"/><path d="M8.2 3v3.2c0 2.2 3.8 3.4 3.8 5.8s-3.8 3.6-3.8 5.8V21"/>'
                 '<path d="M15.8 3v3.2c0 2.2-3.8 3.4-3.8 5.8s3.8 3.6 3.8 5.8V21"/>',
    "play": '<path d="M8.5 5.5v13l10-6.5z"/>',
    "pause": '<path d="M9 5.5v13M15 5.5v13"/>',
    "dot": '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="2.2"/>',
    "minus": '<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/>',
    "book": '<path d="M12 6.2c-2.4-1.3-5.2-1.3-8 0v12.6c2.8-1.3 5.6-1.3 8 0z"/>'
            '<path d="M12 6.2c2.4-1.3 5.2-1.3 8 0v12.6c-2.8-1.3-5.6-1.3-8 0z"/>',
    "sprout": '<path d="M12 21v-9.5"/><path d="M12 11.5c0-4 2.8-6.5 7.5-6.5 0 4-2.8 6.5-7.5 6.5z"/>'
              '<path d="M12 15c0-3-2.3-5-6.5-5 0 3 2.3 5 6.5 5z"/>',
    "target": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.2"/>',
    "sparkle": '<path d="M12 3l2.1 6.9L21 12l-6.9 2.1L12 21l-2.1-6.9L3 12l6.9-2.1z"/>',
    "down": '<path d="M12 4.5v15M6 13.5l6 6 6-6"/>',
    "up": '<path d="M12 19.5v-15M6 10.5l6-6 6 6"/>',
    "server": '<rect x="4" y="4.5" width="16" height="6.5" rx="1.5"/><rect x="4" y="13" width="16" height="6.5" '
              'rx="1.5"/><path d="M7.6 7.75h.01M7.6 16.25h.01"/>',
}


def icon(name, size, color, weight=2.0):
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{weight}" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>')


def badge(name, size, bg, fg="#ffffff"):
    """A pictogram in a filled circle."""
    return (f'<div class="badge" style="width:{size}px;height:{size}px;background:{bg}">'
            f'{icon(name, round(size * 0.54), fg)}</div>')


def number(n, size, bg):
    """A step's number in a filled circle."""
    return (f'<div class="num" style="width:{size}px;height:{size}px;background:{bg};'
            f'font-size:{round(size * 0.5)}px">{n}</div>')


def tag(role, word, pic=None):
    """Who acts: a small filled label, with the role's pictogram when it has one."""
    inner = (icon(pic, 18, "#ffffff", 2.2) if pic else "") + f"<span>{esc(word)}</span>"
    return f'<div class="tag" style="background:{ROLE[role]["strong"]}">{inner}</div>'


# ---- connectors -----------------------------------------------------------------------------------------------

class Wires:
    """The thick connectors of one picture, drawn in one SVG layer under the tiles' text."""

    def __init__(self):
        self.parts = []

    def line(self, pts, color, width=8, head=True, tail=False, dash=None, radius=14):
        """A straight or right-angled connector through pts, corners rounded, an arrowhead at its end."""
        pts = [(float(x), float(y)) for x, y in pts]
        hl, hw = width * 1.9, width * 2.5            # the head's length and width

        def unit(a, b):
            d = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
            return (b[0] - a[0]) / d, (b[1] - a[1]) / d

        heads = []
        if head:
            ux, uy = unit(pts[-2], pts[-1])
            heads.append((pts[-1], ux, uy))
            pts[-1] = (pts[-1][0] - ux * (hl - 1), pts[-1][1] - uy * (hl - 1))
        if tail:
            ux, uy = unit(pts[1], pts[0])
            heads.append((pts[0], ux, uy))
            pts[0] = (pts[0][0] - ux * (hl - 1), pts[0][1] - uy * (hl - 1))
        d = [f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"]
        for i in range(1, len(pts) - 1):
            ax, ay = unit(pts[i], pts[i - 1])
            bx, by = unit(pts[i], pts[i + 1])
            r = min(radius, math.dist(pts[i], pts[i - 1]) / 2, math.dist(pts[i], pts[i + 1]) / 2)
            d.append(f"L{pts[i][0] + ax * r:.1f},{pts[i][1] + ay * r:.1f}")
            d.append(f"Q{pts[i][0]:.1f},{pts[i][1]:.1f} {pts[i][0] + bx * r:.1f},{pts[i][1] + by * r:.1f}")
        d.append(f"L{pts[-1][0]:.1f},{pts[-1][1]:.1f}")
        dashes = f' stroke-dasharray="{dash}"' if dash else ""
        cap = "butt" if (head or dash) else "round"
        self.parts.append(f'<path d="{" ".join(d)}" fill="none" stroke="{color}" stroke-width="{width}" '
                          f'stroke-linecap="{cap}" stroke-linejoin="round"{dashes}/>')
        for (tx, ty), ux, uy in heads:
            bx, by = tx - ux * hl, ty - uy * hl
            px, py = -uy * hw / 2, ux * hw / 2
            self.parts.append(f'<path d="M{tx:.1f},{ty:.1f} L{bx + px:.1f},{by + py:.1f} '
                              f'L{bx - px:.1f},{by - py:.1f} Z" fill="{color}" stroke="{color}" '
                              f'stroke-width="2" stroke-linejoin="round"/>')

    def raw(self, svg):
        self.parts.append(svg)

    def html(self, height):
        return (f'<svg class="wires" width="{W}" height="{height}" viewBox="0 0 {W} {height}">'
                + "".join(self.parts) + "</svg>")


# ---- the page -------------------------------------------------------------------------------------------------

# No text is under 17.5 px: the README shows a picture at about two thirds of the page's width.
CSS = f"""
*{{box-sizing:border-box;margin:0;padding:0}}
html,body{{background:{BG}}}
body{{width:{W}px;font-family:{FONT};color:{INK};-webkit-font-smoothing:antialiased;text-rendering:geometricPrecision}}
.pic{{position:relative;width:{W}px;overflow:hidden;background:{BG}}}
.pic>*{{position:absolute;z-index:2}}
.pic>.under{{z-index:0}}
.h1{{left:40px;top:28px;font-size:30px;line-height:36px;font-weight:700;letter-spacing:-.3px}}
.sub{{left:40px;top:70px;width:800px;font-size:18px;line-height:24px;color:{MUTED}}}
.wires{{left:0;top:0;z-index:1}}
.tile{{border-radius:16px;display:flex;align-items:center;gap:14px;padding:0 18px}}
.tile.stack{{flex-direction:column;justify-content:center;gap:0;text-align:center;padding:0 12px}}
.t{{font-size:20px;line-height:24px;font-weight:700}}
.t18{{font-size:18px;line-height:22px;font-weight:700}}
.c{{font-size:17.5px;line-height:23px;margin-top:3px}}
.grow{{flex:1 1 auto;min-width:0}}
.badge,.num{{flex:none;border-radius:50%;display:flex;align-items:center;justify-content:center}}
.num{{color:#fff;font-weight:700}}
.chip{{transform:translate(-50%,-50%);background:#fff;border-radius:999px;padding:4px 13px;font-size:17.5px;
  line-height:22px;font-weight:700;white-space:nowrap}}
.lab{{font-size:17.5px;line-height:23px;transform:translateY(-50%)}}
.lab div{{display:flex;align-items:center;gap:5px;white-space:nowrap}}
.tag{{flex:none;display:flex;align-items:center;gap:6px;border-radius:999px;padding:5px 12px 5px 10px;color:#fff;
  font-size:17.5px;line-height:22px;font-weight:700}}
.pill{{border-radius:999px;display:flex;align-items:center;justify-content:center;gap:8px;font-size:18px;
  line-height:22px;font-weight:700}}
.mono{{font-family:{MONO};font-size:17.5px;line-height:22px;border-radius:8px;padding:4px 9px;white-space:nowrap}}
.row{{display:flex;align-items:center;gap:8px}}
"""


def page(height, body):
    return (f'<!doctype html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>'
            f'<div class="pic" style="height:{height}px">{body}</div></body></html>')


def box(x, y, w, h, inner, bg, cls="tile", color=INK, style=""):
    return (f'<div class="{cls}" style="left:{x}px;top:{y}px;width:{w}px;height:{h}px;background:{bg};'
            f'color:{color};{style}">{inner}</div>')


def head(title, point):
    return f'<div class="h1">{esc(title)}</div><div class="sub">{esc(point)}</div>'


def chip(x, y, text, color=INK):
    return f'<div class="chip" style="left:{x}px;top:{y}px;color:{color}">{esc(text)}</div>'


def lab(x, y, rows, color=INK):
    """Lines of plain text beside a connector, the block's middle at y. A row is text, or (pictogram, text)."""
    out = []
    for r in rows:
        if isinstance(r, tuple):
            out.append(f"<div>{icon(r[0], 17, color, 2.4)}<span>{esc(r[1])}</span></div>")
        else:
            out.append(f"<div>{esc(r)}</div>")
    return f'<div class="lab" style="left:{x}px;top:{y}px;color:{color}">{"".join(out)}</div>'


def lines(text):
    """Text for a page, a line break where the text has one."""
    return "<br>".join(esc(part) for part in text.split("\n"))


def words(title, caption=None, tcls="t", ccolor=None):
    c = f'<div class="c"{f" style=color:{ccolor}" if ccolor else ""}>{esc(caption)}</div>' if caption else ""
    return f'<div class="grow"><div class="{tcls}">{esc(title)}</div>{c}</div>'


# ---- 1. who does what -----------------------------------------------------------------------------------------

def team():
    R = ROLE
    w = Wires()
    out = [head("Who does what",
                "The dispatcher handles routine work and passes on to the master only what needs a decision.")]
    p, m = 320, 496    # the top of the planner's tile, and of the two large tiles under it
    s = m + 280        # the top of the tiles around them
    H = m + 512

    def big(x, y, role, pic, title, caption, h=180, mark=56):
        return box(x, y, 290, h, badge(pic, mark, "rgba(255,255,255,.2)") + words(title, caption, "t"),
                   R[role]["strong"], color="#ffffff", style="font-size:22px")

    def side(x, y, role, pic, title, caption):
        inner = (badge(pic, 40, R[role]["strong"]) + f'<div class="t18" style="margin-top:9px">{esc(title)}</div>'
                 f'<div class="c" style="color:{R[role]["deep"]}">{esc(caption)}</div>')
        return box(x, y, 185, 116, inner, R[role]["tint"], "tile stack")

    def arrow_text(x, y, wd, h, rows):
        return (f'<div style="left:{x}px;top:{y}px;width:{wd}px;height:{h}px;display:flex;align-items:center;'
                'justify-content:center;text-align:center;color:#fff;font-size:17.5px;line-height:22px;'
                f'font-weight:700">{"<br>".join(esc(r) for r in rows)}</div>')

    def lab_before(x, y, text):
        """Plain text to the left of a connector: its right edge at x, its middle at y."""
        return (f'<div class="lab" style="right:{W - x}px;top:{y}px;text-align:right;white-space:nowrap">'
                f'{lines(text)}</div>')

    def lab_ways(x, y, rows):
        """Like lab with a pictogram a row, for rows of two lines: the pictogram stays beside the first."""
        inner = "".join(f'<div style="align-items:flex-start"><div style="margin-top:3px">{icon(pic, 17, INK, 2.4)}'
                        f'</div><span>{lines(text)}</span></div>' for pic, text in rows)
        return f'<div class="lab" style="left:{x}px;top:{y}px">{inner}</div>'

    # the owner and the status page
    out.append(box(40, 124, 290, 84, badge("person", 48, R["owner"]["strong"])
                   + words("The owner", "keeps the important decisions", ccolor=R["owner"]["deep"]),
                   R["owner"]["tint"]))
    out.append(box(550, 124, 290, 84, badge("page", 48, R["page"]["strong"])
                   + words("The status page", "one page per project", ccolor=R["page"]["deep"]),
                   R["page"]["tint"]))
    w.line([(550, 166), (330, 166)], R["page"]["strong"])
    out.append(chip(440, 166, "read any time", R["page"]["deep"]))

    # the owner and the master: their two connectors pass the planner on its left
    w.line([(62, 208), (62, m)], R["owner"]["strong"])
    out.append(lab(80, (208 + p) // 2, ["goal, limits,", "approvals"]))
    w.line([(226, m), (226, 208)], R["master"]["strong"])
    out.append(lab_before(208, m - 70, "questions, new\nbest scores,\nresearch results"))

    # the planner, between the two: it talks with the owner; the master gets its findings on the day's plan, what
    # the owner approved, and a suggestion when a line of research has stalled
    # (a thinner, dashed connector); nothing goes between the planner and the dispatcher
    out.append(big(250, p, "planner", "target", "The planner", "plans and advises", 88, 48))
    w.line([(270, 208), (270, p)], R["owner"]["strong"])
    w.line([(306, p), (306, 208)], R["planner"]["strong"])
    out.append(lab_ways(324, (208 + p) // 2, [("down", "talks about where\nthe project goes"),
                                              ("up", "daily suggestions,\nfor approval")]))
    w.line([(288, p + 88), (288, m)], R["planner"]["strong"], width=6, dash="10 6.9")
    out.append(lab(306, (p + 88 + m) // 2,
                   ["findings on the day's plan,", "what the owner approved,", "and a stalled line"]))

    # the two large tiles, and what goes between them: the master's requests one way, the bundled news the other
    out.append(big(40, m, "master", "compass", "The master", "plans, decides, submits"))
    out.append(big(550, m, "dispatcher", "tray", "The dispatcher", "runs the routine, the jobs and most wake‑ups"))
    blue = R["master"]["strong"]
    w.raw(f'<path d="M540,{m + 46} L502,{m + 10} L502,{m + 20} L350,{m + 20} Q340,{m + 20} 340,{m + 30} '
          f'L340,{m + 62} Q340,{m + 72} 350,{m + 72} L502,{m + 72} L502,{m + 82} Z" fill="{blue}" stroke="{blue}" '
          f'stroke-width="6" stroke-linejoin="round"/>')
    out.append(arrow_text(348, m + 20, 170, 52, ["what to run,", "in plain words"]))
    w.raw(f'<path d="M340,{m + 133} L378,{m + 88} L378,{m + 96} L530,{m + 96} Q540,{m + 96} 540,{m + 106} '
          f'L540,{m + 160} Q540,{m + 170} 530,{m + 170} L378,{m + 170} L378,{m + 178} Z" fill="{INK}" '
          f'stroke="{INK}" stroke-width="6" stroke-linejoin="round"/>')
    out.append(arrow_text(380, m + 96, 158, 74, ["only what needs", "a decision,", "in one bundle"]))

    # the dispatcher builds the status page
    w.line([(695, m), (695, 208)], R["dispatcher"]["strong"])
    out.append(chip(695, (208 + m) // 2, "builds", R["dispatcher"]["deep"]))

    # around them: the reviewers are the master's readers; the jobs, the checks and the machines are the dispatcher's
    out.append(side(40, s, "review", "magnifier", "Outside reviewers", "if the owner asks"))
    out.append(side(245, s, "work", "gear", "Jobs", "an agent file each"))
    out.append(side(450, s, "tool", "clock", "Scheduled checks", "they only read"))
    out.append(side(655, s, "calm", "server", "Fleet manager", "shared machines"))
    w.line([(76, m + 180), (76, s)], R["review"]["strong"], tail=True)
    out.append(lab(94, m + 230, [("down", "the plan for the day"), ("up", "findings")]))
    w.line([(570, m + 180), (570, m + 230), (337, m + 230), (337, s)], R["work"]["strong"], tail=True)
    out.append(chip(452, m + 230, "runs and results", R["work"]["deep"]))
    w.line([(622, s), (622, m + 180)], R["tool"]["strong"])
    out.append(chip(622, m + 230, "news", R["tool"]["deep"]))
    w.line([(760, m + 180), (760, s)], R["calm"]["strong"], tail=True)
    out.append(chip(760, m + 230, "machines", R["calm"]["deep"]))

    # Kaggle, under everything
    out.append(box(40, m + 420, 800, 56,
                   f'<div style="flex:none;background:{R["kaggle"]["strong"]};color:#fff;border-radius:12px;'
                   f'padding:7px 18px;font-size:20px;line-height:24px;font-weight:700">Kaggle</div>'
                   f'<div style="font-size:17.5px;line-height:23px;color:{R["kaggle"]["deep"]}">The checks only '
                   f'read. Every change needs the owner\'s approval.</div>',
                   R["kaggle"]["tint"], style="padding:0 10px"))
    return "team.png", H, w.html(H) + "".join(out)


# ---- 2. the hourly check --------------------------------------------------------------------------------------

def hourly_check():
    H = 722
    R = ROLE
    w = Wires()
    out = [head("The hourly check",
                "A script looks every hour. An agent is started only when something needs a decision.")]
    tool, disp, calm = R["tool"], R["dispatcher"], R["calm"]

    def step(y, n, pic, title, caption):
        inner = (number(n, 44, tool["strong"]) + words(title, caption, ccolor=tool["deep"])
                 + icon(pic, 34, tool["strong"]))
        return box(40, y, 800, 76, inner, tool["tint"])

    w.line([(78, 162), (78, 254)], RAIL, head=False)
    out.append(step(124, 1, "clock", "The hourly wake-up is due", "once an hour, on a schedule"))
    out.append(step(216, 2, "script", "A script does the check",
                    "in a single call, with no model call, and it changes nothing"))

    # the fork
    w.line([(440, 324), (185, 324), (185, 356)], calm["strong"])
    w.line([(440, 324), (605, 324), (605, 356)], disp["strong"])
    w.line([(440, 292), (440, 324)], tool["strong"], head=False)
    w.raw(f'<circle cx="440" cy="324" r="9" fill="{tool["strong"]}"/>')

    # the quiet lane
    quiet = (icon("moon", 60, calm["strong"], 1.8)
             + '<div style="font-size:24px;line-height:30px;font-weight:700;margin-top:14px">Quiet hour</div>'
             + f'<div style="font-size:18px;line-height:24px;margin-top:6px;color:{calm["deep"]}">'
               'No agent is started.</div>'
             + f'<div style="margin-top:22px;background:#fff;color:{calm["deep"]};border-radius:999px;'
               'padding:5px 14px;font-size:17.5px;line-height:22px;font-weight:700">most hours</div>')
    out.append(box(40, 356, 290, 326, quiet, calm["tint"], "tile stack"))

    # the lane with something to do
    out.append(box(370, 356, 470, 84, badge("bell", 48, "rgba(255,255,255,.2)")
                   + words("Something needs a look", "The dispatcher is started, with the reasons."),
                   disp["strong"], color="#ffffff"))
    w.line([(408, 440), (408, 648)], disp["strong"], head=False, width=6)

    def lane(y, n, title, caption, right):
        inner = number(n, 40, disp["strong"]) + words(title, caption, "t18", disp["deep"]) + right
        return box(370, y, 470, 68, inner, disp["tint"])

    out.append(lane(454, 3, "It handles routine items itself", None, badge("tray", 34, disp["strong"])))
    out.append(lane(534, 4, "Only what needs a decision", "one message to the master",
                    tag("master", "master", "compass")))
    out.append(lane(614, 5, "The hour is marked done", None, badge("check", 34, disp["strong"])))
    return "hourly-check.png", H, w.html(H) + "".join(out)


# ---- 3. submitting an entry -----------------------------------------------------------------------------------

def submit():
    H = 714
    R = ROLE
    w = Wires()
    out = [head("Submitting an entry",
                "A submission cannot be taken back, so it goes through a few checks first.")]
    steps = [
        ("tool", "tool", "script", "See what is new since the last look", "the forum, the notebooks, the leaderboard"),
        ("master", "master", "compass", "Confirm it was read", "posts by the hosts come first"),
        ("tool", "tool", "script", "Check the entry's record", "the exact command, or why it is refused"),
        ("owner", "owner", "person", "The owner approves", "unless approval was given in advance"),
        ("kaggle", "Kaggle", None, "One submission", "Kaggle answers accepted, refused or unclear"),
        ("tool", "tool", "script", "The outcome is saved", "in the entry's record"),
        ("work", "job", "gear", "A background job waits for the score", None),
    ]
    w.line([(78, 159), (78, 639)], RAIL, head=False)
    for i, (role, who, pic, title, caption) in enumerate(steps):
        inner = (number(i + 1, 44, R[role]["strong"]) + words(title, caption, "t18", R[role]["deep"])
                 + tag(role, who, pic))
        out.append(box(40, 124 + i * 80, 550, 70, inner, R[role]["tint"], style="padding:0 16px"))

    bad = R["bad"]
    items = ["an entry that does not say what it is for",
             "a news check that is old or not confirmed",
             "a third try of the same idea after two that decided nothing"]
    rows = "".join(
        f'<div style="display:flex;gap:10px;align-items:flex-start;margin-top:16px">{badge("cross", 26, bad["strong"])}'
        f'<div style="font-size:17.5px;line-height:23px;color:{bad["deep"]};padding-top:2px">{esc(t)}</div></div>'
        for t in items)
    out.append(box(614, 124, 226, 338,
                   f'<div style="width:100%"><div class="t18" style="color:{bad["deep"]}">The tool refuses</div>'
                   f'{rows}</div>', bad["tint"], style="padding:0 18px"))
    out.append(box(614, 472, 226, 202,
                   '<div><div style="font-size:18px;line-height:24px;font-weight:700">The only way to submit</div>'
                   '<div style="font-size:17.5px;line-height:23px;margin-top:8px;opacity:.92">The wrapper '
                   'refuses a submission made any other way.</div>'
                   '<div style="font-size:17.5px;line-height:23px;margin-top:8px;opacity:.92">The tool never '
                   'retries by itself.</div></div>',
                   INK, color="#ffffff", style="padding:0 18px"))
    return "submit.png", H, w.html(H) + "".join(out)


# ---- 4. a run record ------------------------------------------------------------------------------------------

def run_record():
    H = 620
    R = ROLE
    w = Wires()
    out = [head("A run record",
                "Every run writes down how it went, so nobody waits for a reply.")]
    tool, good, bad, off = R["tool"], R["good"], R["bad"], R["off"]

    # left: the life of a run
    out.append(box(40, 124, 346, 456, "", "#ffffff", "tile under"))
    out.append('<div class="t18" style="left:60px;top:142px">The life of a run</div>')

    def pill(x, y, wd, word, pic, bg, fg, ic):
        return box(x, y, wd, 44, icon(pic, 18, ic, 2.4) + f"<span>{esc(word)}</span>", bg, "pill", fg)

    def note(x, y, wd, text, align="center"):
        return (f'<div style="left:{x}px;top:{y}px;width:{wd}px;transform:translateY(-50%);text-align:{align};'
                f'font-size:17.5px;line-height:22px;color:{MUTED}">{lines(text)}</div>')

    out.append(pill(60, 180, 306, "ready", "dot", tool["tint"], INK, tool["strong"]))
    w.line([(213, 224), (213, 252)], tool["strong"], width=6)
    out.append(pill(60, 252, 306, "running", "play", tool["strong"], "#ffffff", "#ffffff"))
    w.line([(308, 296), (308, 326)], tool["strong"], width=5, tail=True)
    out.append(pill(250, 326, 116, "waiting", "pause", tool["tint"], INK, tool["strong"]))
    out.append(note(60, 348, 138, "it can wait and\nstart again", "right"))
    w.line([(213, 392), (134, 392), (134, 414)], good["strong"], width=6, radius=10)
    w.line([(213, 392), (292, 392), (292, 414)], bad["strong"], width=6, radius=10)
    w.line([(213, 296), (213, 392)], tool["strong"], width=6, head=False)
    w.raw(f'<circle cx="213" cy="392" r="7" fill="{tool["strong"]}"/>')
    out.append(pill(60, 414, 148, "done", "check", good["strong"], "#ffffff", "#ffffff"))
    out.append(pill(218, 414, 148, "failed", "cross", bad["strong"], "#ffffff", "#ffffff"))
    out.append(note(60, 473, 148, "it ran"))
    out.append(note(218, 473, 148, "it did not run"))
    out.append(f'<div style="left:60px;top:498px;width:306px;height:2px;background:{BG}"></div>')
    out.append(pill(60, 516, 130, "cancelled", "minus", off["tint"], off["deep"], off["strong"]))
    out.append(note(202, 538, 164, "the side exit, from\nready, running\nor waiting", "left"))

    # right: the three questions
    cards = [("play", "Did it run?", "ran", [("true", None), ("false", None)]),
             ("check", "Did its own check pass?", "test", [("pass", None), ("fail", None), ("none", None)]),
             ("flag", "May the next step start?", "launch", [("allowed", None), ("held", None), ("n/a", None)])]
    for i, (pic, question, field, values) in enumerate(cards):
        vals = "".join(f'<div class="mono" style="background:{tool["tint"]};color:{tool["deep"]}">{esc(v)}</div>'
                       for v, _ in values)
        inner = (badge(pic, 46, tool["strong"])
                 + f'<div class="grow"><div class="t">{esc(question)}</div>'
                   f'<div class="row" style="margin-top:8px">{vals}</div></div>'
                 + f'<div class="mono" style="align-self:flex-start;margin-top:14px;color:{MUTED};padding:0">'
                   f'{esc(field)}</div>')
        out.append(box(410, 124 + i * 106, 430, 96, inner, "#ffffff"))

    # the example
    def val(pic, color, text):
        return (f'<div class="mono" style="background:#fff;color:{INK};display:flex;align-items:center;gap:5px">'
                f'{icon(pic, 17, color, 3)}{esc(text)}</div>')

    example = ('<div style="width:100%"><div style="font-size:18px;line-height:23px;font-weight:700">It ran, its '
               'check said no: next step held.</div>'
               f'<div class="row" style="margin-top:10px;gap:7px;flex-wrap:wrap">{val("check", good["strong"], "ran: true")}'
               f'{val("cross", bad["strong"], "test: fail")}{val("pause", off["strong"], "launch: held")}</div></div>')
    out.append(box(410, 442, 430, 138, example, INK, color="#ffffff"))
    return "run-record.png", H, w.html(H) + "".join(out)


# ---- 5. the phases of a competition ---------------------------------------------------------------------------

def phases():
    H = 690
    R = ROLE
    w = Wires()
    out = [head("From the first hour to the final picks",
                "What happens in each phase of a competition, and which steps are the owner's.")]
    rows = [
        ("clock", "First hour", None, [("Private repo and\nbasic files", False), ("Kaggle sign-in", False),
                                       ("The owner accepts\nthe rules", True)]),
        ("book", "Day 0", None, [("The rules read and summarized", False),
                                 ("Data, leaderboard, forum and\npublic notebooks read", False)]),
        ("sprout", "Phase 0", "one day", [("A simple baseline of our own", False),
                                          ("The best public notebook\nreproduced", False)]),
        ("target", "Later phases", None, [("Each with a goal on\nthe leaderboard", False),
                                          ("A challenger from\nthe first week", False)]),
        ("sparkle", "Clean phase", None, [("When the owner calls for it", True),
                                          ("The best result rebuilt\nfrom clean parts", False)]),
        ("flag", "Deadline", None, [("The owner chooses the final picks", True)]),
    ]
    top, pitch, high = 124, 90, 76
    w.line([(64, top + high / 2), (64, top + 5 * pitch + high / 2)], RAIL, head=False, width=10)
    own = R["owner"]
    for i, (pic, name, note, points) in enumerate(rows):
        y = top + i * pitch
        out.append(f'<div style="left:40px;top:{y + (high - 48) // 2}px">{badge(pic, 48, INK)}</div>')
        chips = []
        for text, owners in points:
            if owners:
                chips.append(f'<div style="display:flex;align-items:center;gap:7px;background:{own["tint"]};'
                             f'color:{own["deep"]};border-radius:12px;padding:8px 12px;font-size:17.5px;'
                             f'line-height:22px;font-weight:700;white-space:nowrap">'
                             f'<div style="flex:none;display:flex">'
                             f'{icon("person", 19, own["deep"], 2.4)}</div><span>{lines(text)}</span></div>')
            else:
                chips.append(f'<div style="background:{R["tool"]["tint"]};border-radius:12px;padding:8px 12px;'
                             f'font-size:17.5px;line-height:22px;white-space:nowrap">{lines(text)}</div>')
        sub = f'<div class="c" style="color:{MUTED};margin-top:1px">{esc(note)}</div>' if note else ""
        inner = (f'<div style="flex:none;width:128px"><div class="t18">{esc(name)}</div>{sub}</div>'
                 f'<div class="row grow">{"".join(chips)}</div>')
        out.append(box(104, y, 736, high, inner, "#ffffff"))
    return "phases.png", H, w.html(H) + "".join(out)


PICTURES = (team, hourly_check, submit, run_record, phases)


# ---- the browser and the files --------------------------------------------------------------------------------

def find_chrome(named):
    """The browser to photograph the pages with: --chrome, CHROME, Playwright's newest Chromium, then PATH."""
    if named:
        if not (os.path.isfile(named) and os.access(named, os.X_OK)):
            raise SystemExit(f"--chrome {named}: no such program")
        return named
    env = os.environ.get("CHROME")
    if env:
        if not (os.path.isfile(env) and os.access(env, os.X_OK)):
            raise SystemExit(f"CHROME={env}: no such program")
        return env
    found = []
    for p in (pathlib.Path.home() / ".cache" / "ms-playwright").glob("chromium-*/chrome-linux*/chrome"):
        m = re.search(r"chromium-(\d+)", str(p))
        if m and os.access(p, os.X_OK):
            found.append((int(m.group(1)), str(p)))
    if found:
        return max(found)[1]
    for name in ("chromium", "chromium-browser", "google-chrome"):
        path = shutil.which(name)
        if path:
            return path
    raise SystemExit(
        "make_diagrams: no Chromium or Chrome found, and the pictures are photographed by one.\n"
        "Install one (for example `npx playwright install chromium`, or your system's chromium package),\n"
        "or name one that you have: --chrome PATH, or the environment variable CHROME=PATH.")


def png_size(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise ValueError("not a PNG file")
    return struct.unpack(">II", data[16:24])


def tighten(data):
    """The same PNG with its pixel data packed again at zlib's best level: the same picture in fewer bytes."""
    chunks, pos = [], 8
    while pos < len(data):
        size, kind = struct.unpack(">I4s", data[pos:pos + 8])
        chunks.append((kind, data[pos + 8:pos + 8 + size]))
        pos += 12 + size
    raw = zlib.decompress(b"".join(body for kind, body in chunks if kind == b"IDAT"))
    packed = zlib.compress(raw, 9)
    out, done = [data[:8]], False
    for kind, body in chunks:
        if kind == b"IDAT":
            if done:
                continue
            body, done = packed, True
        out.append(struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body)))
    smaller = b"".join(out)
    return smaller if len(smaller) < len(data) else data


def shoot(chrome, html, height, png, profile):
    """One page photographed at twice its size."""
    cmd = [chrome, "--headless", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
           f"--user-data-dir={profile}", f"--force-device-scale-factor={SCALE}", f"--window-size={W},{height}",
           "--default-background-color=ffffffff", f"--screenshot={png}", html.as_uri()]
    try:
        done = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
    except subprocess.TimeoutExpired:
        raise SystemExit(f"{png.name}: the browser did not finish in 120 seconds: {chrome}")
    if not png.is_file():
        tail = done.stdout.decode("utf-8", "replace").strip().splitlines()[-3:]
        raise SystemExit(f"{png.name}: the browser wrote no picture (exit {done.returncode}): " + " | ".join(tail))


def main(argv):
    ap = argparse.ArgumentParser(description="Draws the five infographics of the plugin's README as PNG files.")
    ap.add_argument("--chrome", metavar="PATH", help="the Chromium or Chrome to use")
    ap.add_argument("--only", nargs="+", metavar="NAME", help="only these pictures, by file name (team.png ...)")
    ap.add_argument("--html", metavar="DIR", help="keep the pages in DIR, and write the PNGs there too")
    a = ap.parse_args(argv)
    chrome = find_chrome(a.chrome)
    made = [make() for make in PICTURES]
    if a.only:
        want = {n if n.endswith(".png") else n + ".png" for n in a.only}
        unknown = want - {name for name, _h, _b in made}
        if unknown:
            raise SystemExit("no such picture: " + ", ".join(sorted(unknown)))
        made = [m for m in made if m[0] in want]
    work = pathlib.Path(tempfile.mkdtemp(prefix="kaggle-diagrams-"))
    try:
        pages = pathlib.Path(a.html).resolve() if a.html else work
        pages.mkdir(parents=True, exist_ok=True)
        target = pages if a.html else HERE
        for name, height, body in made:
            html = pages / (name[:-4] + ".html")
            html.write_text(page(height, body), encoding="utf-8")
            shot = work / name
            shoot(chrome, html, height, shot, work / "profile")
            data = tighten(shot.read_bytes())
            size = png_size(data)
            if size != (W * SCALE, height * SCALE):
                raise SystemExit(f"{name}: the picture is {size[0]} x {size[1]} px, not "
                                 f"{W * SCALE} x {height * SCALE}")
            (target / name).write_bytes(data)
            print(f"{name}: {size[0]} x {size[1]} px, {len(data)} bytes")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
