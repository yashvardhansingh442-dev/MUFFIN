#!/usr/bin/env python3
"""Generate 4-color pixel-art SVG assets in docs/assets/ from real repository data.

Palette (strictly 4 colors):
    BLACK  = #000000
    WHITE  = #FFFFFF
    ORANGE = #FF6B00
    ORANGE    = #FF1E26

Every number is measured (LOC, tests, coverage, latency) or parsed from docs/reference.md.

    pip install -e ".[dev]" pytest-cov
    python scripts/make_readme_assets.py
"""
from __future__ import annotations

import html
import json
import platform
import re
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "assets"
sys.path.insert(0, str(ROOT / "src"))

# Strictly 4 colors
BLACK = "#000000"
WHITE = "#FFFFFF"
ORANGE = "#FF6B00"


def run(*args: str) -> str:
    return subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True).stdout


def measure() -> dict:
    s: dict = {"py_version": platform.python_version()}
    s["loc"] = {
        p.stem: sum(1 for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip())
        for p in sorted((ROOT / "src" / "muffin").glob("*.py"))
    }
    collected = run("-m", "pytest", "--collect-only", "-q")
    per_file = Counter(
        m.group(1)
        for m in re.finditer(r"^tests[\\/](\w+)\.py::", collected, re.M)
    )
    s["tests"] = dict(per_file)
    s["n_tests"] = sum(per_file.values())

    cov_json = Path(tempfile.mkdtemp()) / "cov.json"
    out = run("-m", "pytest", "-q", "--cov=muffin", f"--cov-report=json:{cov_json}")
    m = re.search(r"in ([\d.]+)s", out)
    s["test_seconds"] = float(m.group(1)) if m else None
    mp = re.search(r"(\d+) passed", out)
    mf = re.search(r"(\d+) failed", out)
    s["passed"] = int(mp.group(1)) if mp else 0
    s["failed"] = int(mf.group(1)) if mf else 0
    s["cov"], s["cov_total"] = {}, None
    if cov_json.exists():
        data = json.loads(cov_json.read_text(encoding="utf-8"))
        s["cov"] = {Path(k).stem: v["summary"]["percent_covered"] for k, v in data["files"].items()}
        s["cov_total"] = data["totals"]["percent_covered"]

    from muffin import Action, Agent, Policy, Runtime, SafetyLayer, rules

    def check_latency(extra_rules: int, n: int) -> list[float]:
        pr = {
            "send": [
                rules.only_keys("to", "body"),
                rules.email_domain("to", "example.com"),
                rules.max_len("body", 200),
            ] + [rules.max_len("body", 200)] * extra_rules
        }
        layer = SafetyLayer()
        layer.register("a", Policy({"send"}, costs={"send": 1}, param_rules=pr))
        act = Action("send", {"to": "a@example.com", "body": "hi"})
        ts = []
        for _ in range(n):
            t = time.perf_counter()
            layer.check("a", act)
            ts.append((time.perf_counter() - t) * 1e6)
        return ts

    def best(extra_rules: int, n: int) -> list[float]:
        runs = [check_latency(extra_rules, n) for _ in range(3)]
        return min(runs, key=statistics.median)

    base = best(0, 12000)
    s["lat_samples"] = base
    s["lat"] = {3: base, 8: best(5, 4000), 23: best(20, 4000)}

    class Ping(Agent):
        def decide(self):
            return Action("send", {})

        def act(self, action):
            return "ok"

    rt = Runtime()
    aid = rt.spawn(Ping(), Policy({"send"}, costs={"send": 1}))
    rt.start(aid)
    n = 2500
    timings = []
    for _ in range(3):
        t = time.perf_counter()
        for _ in range(n):
            rt.step(aid)
        timings.append((time.perf_counter() - t) / n * 1e6)
    s["step_us"] = min(timings)

    doc = (ROOT / "docs" / "reference.md").read_text(encoding="utf-8")

    road = doc[doc.index("## 16. Roadmap"): doc.index("## 17.")]
    s["roadmap"] = []
    for block in re.split(r"^### ", road, flags=re.M)[1:]:
        title = block.splitlines()[0]
        label = re.match(r"Stage (\w)", title)
        clean_title = re.sub(r"^Stage \w:\s*", "", title).replace("*(in progress)*", "").strip()
        s["roadmap"].append((
            label.group(1) if label else title[:1],
            clean_title,
            block.count("- [x]"),
            block.count("- [ ]"),
        ))

    own = doc[doc.index("### 7.3"): doc.index("### 7.4")]
    s["owasp"] = []
    for row in re.findall(r"^\| (ASI\d+) ([^|]+)\| ([^|]+)\|", own, re.M):
        status = re.sub(r"[*`]", "", row[2]).strip().split()[0].lower()
        s["owasp"].append((row[0], row[1].strip(), {"partial": "Partial", "none": "None"}.get(status, "N/A")))

    lim = doc[doc.index("## 15."): doc.index("## 16.")]
    sev: Counter[str] = Counter()
    for row in re.findall(r"^\| (L\d+) \|.*?\| ([^|]+) \|[^|]*\|$", lim, re.M):
        m = re.match(r"(Low-Medium|Low|Medium|High|Fixed|n/a)", row[1].strip())
        sev[m.group(1) if m else "Other"] += 1
    s["limits"] = sev
    return s


def percentile(vals: list[float], p: float) -> float:
    sv = sorted(vals)
    idx = min(len(sv) - 1, max(0, int(len(sv) * p / 100.0)))
    return sv[idx]


# --------------------------------------------------------------------------- pixel font
# 5x7 bitmap glyphs, one int per row. Drawn as paths so GitHub renders them the same everywhere.
_ROWS = """
A 14 17 17 31 17 17 17|B 30 17 17 30 17 17 30|C 14 17 16 16 16 17 14|D 30 17 17 17 17 17 30
E 31 16 16 30 16 16 31|F 31 16 16 30 16 16 16|G 14 17 16 23 17 17 15|H 17 17 17 31 17 17 17
I 14 4 4 4 4 4 14|J 7 2 2 2 2 18 12|K 17 18 20 24 20 18 17|L 16 16 16 16 16 16 31
M 17 27 21 21 17 17 17|N 17 25 21 19 17 17 17|O 14 17 17 17 17 17 14|P 30 17 17 30 16 16 16
Q 14 17 17 17 21 18 13|R 30 17 17 30 20 18 17|S 15 16 16 14 1 1 30|T 31 4 4 4 4 4 4
U 17 17 17 17 17 17 14|V 17 17 17 10 10 4 4|W 17 17 17 21 21 21 10|X 17 17 10 4 10 17 17
Y 17 17 10 4 4 4 4|Z 31 1 2 4 8 16 31|0 14 17 19 21 25 17 14|1 4 12 4 4 4 4 14
2 14 17 1 2 4 8 31|3 30 1 1 14 1 1 30|4 2 6 10 18 31 2 2|5 31 16 30 1 1 17 14
6 6 8 16 30 17 17 14|7 31 1 2 4 8 8 8|8 14 17 17 14 17 17 14|9 14 17 17 15 1 2 12
. 0 0 0 0 0 12 12|, 0 0 0 0 12 4 8|: 0 12 12 0 12 12 0|( 2 4 8 8 8 4 2
) 8 4 2 2 2 4 8|/ 1 1 2 4 8 16 16|- 0 0 0 31 0 0 0|+ 0 4 4 31 4 4 0
= 0 0 31 0 31 0 0|< 2 4 8 16 8 4 2|> 8 4 2 1 2 4 8|? 14 17 1 2 4 0 4
% 24 25 2 4 8 19 3|_ 0 0 0 0 0 0 31|& 12 18 20 8 21 18 13|' 4 4 8 0 0 0 0
"""
GLYPHS = {e[0]: [int(v) for v in e[2:].split()] for e in re.split(r"[|\n]", _ROWS.strip())}


# --------------------------------------------------------------------------- SVG primitives
class SVG:
    def __init__(self, w: int, h: int, title: str = "") -> None:
        self.w, self.h = w, h
        self.parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" shape-rendering="crispEdges">'
        ]
        self.px_box(8, 8, w - 24, h - 24, border=WHITE, shadow=ORANGE, t=6)
        if title:
            self.text(40, 56, title, p=3)
            for i in range((w - 80) // 16):  # dotted divider
                self.rect(40 + i * 16, 68, 8, 4, ORANGE)

    def rect(self, x: float, y: float, w: float, h: float, fill: str = BLACK) -> None:
        self.parts.append(
            f'<rect x="{round(x)}" y="{round(y)}" width="{max(0, round(w))}" '
            f'height="{max(0, round(h))}" fill="{fill}"/>'
        )

    def px_box(self, x: int, y: int, w: int, h: int, border: str = WHITE,
               fill: str = BLACK, shadow: str | None = None, t: int = 4) -> None:
        """Box with notched pixel corners and an optional hard offset shadow."""
        if shadow:
            self.rect(x + t * 2, y + h, w - t * 2, t, shadow)
            self.rect(x + w, y + t * 2, t, h - t * 2, shadow)
        self.rect(x + t, y, w - 2 * t, h, border)
        self.rect(x, y + t, w, h - 2 * t, border)
        self.rect(x + t, y + t, w - 2 * t, h - 2 * t, fill)

    def text(self, x: float, y: float, s: str, p: int = 2,
             color: str = WHITE, anchor: str = "start") -> None:
        """Draw s in the bitmap font; (x, y) is the baseline, p the pixel size."""
        s = s.upper()
        width = max(0, len(s) * 6 - 1) * p
        x = round(x - {"start": 0, "middle": width / 2, "end": width}[anchor])
        assert x >= 0 and x + width <= self.w, f"text overflows canvas: {s!r}"
        top = round(y) - 7 * p
        d = []
        for i, ch in enumerate(s):
            if ch == " ":
                continue
            for r, bits in enumerate(GLYPHS[ch]):
                for c in range(5):
                    if bits & (16 >> c):
                        d.append(f"M{x + (i * 6 + c) * p} {top + r * p}h{p}v{p}h-{p}z")
        self.parts.append(f'<path fill="{color}" d="{"".join(d)}"><title>{html.escape(s)}</title></path>')

    def bar(self, x: int, y: int, w: int, h: int, color: str) -> None:
        for cx in range(x, x + max(w, 12), 14):
            self.rect(cx, y, min(12, x + max(w, 12) - cx), h, color)

    def arrow_r(self, x1: int, y: int, x2: int, color: str = WHITE) -> None:
        self.rect(x1, y - 2, x2 - x1 - 8, 4, color)
        for i, hh in enumerate((16, 8)):
            self.rect(x2 - 8 + i * 4, y - hh / 2, 4, hh, color)

    def arrow_d(self, x: int, y1: int, y2: int, color: str = WHITE) -> None:
        self.rect(x - 2, y1, 4, y2 - y1 - 8, color)
        for i, ww in enumerate((16, 8)):
            self.rect(x - ww / 2, y2 - 8 + i * 4, ww, 4, color)

    def muffin(self, x: int, y: int, p: int) -> None:
        grid = [
            ".......RR.......",
            "......RWRR......",
            "......RRRR......",
            "....OOORROOO....",
            "..OOWOOOOOOOOO..",
            ".OOWOOOOORROOOO.",
            ".OOOORROOOOOOOO.",
            "OOOOOOOOOOOWOOOO",
            "OOOOOOOOOOOOOOOO",
            ".WWWWWWWWWWWWWW.",
            "..WOWWOWWOWWOW..",
            "..WOWWOWWOWWOW..",
            "..WOWWOWWOWWOW..",
            "...WWWWWWWWWW...",
        ]
        colors = {"R": WHITE, "O": ORANGE, "W": WHITE}
        for r, row in enumerate(grid):
            for c, ch in enumerate(row):
                if ch in colors:
                    self.rect(x + c * p, y + r * p, p, p, colors[ch])

    def node(self, x: int, y: int, w: int, h: int, lines: list[tuple[str, str]],
             border: str = WHITE, shadow: str | None = None) -> None:
        self.px_box(x, y, w, h, border=border, shadow=shadow)
        top = y + (h - (len(lines) * 24 - 10)) // 2
        for i, (label, color) in enumerate(lines):
            self.text(x + w // 2, top + 14 + i * 24, label, color=color, anchor="middle")

    def save(self, name: str) -> None:
        OUT.mkdir(parents=True, exist_ok=True)
        path = OUT / name
        path.write_text("\n".join([*self.parts, "</svg>"]) + "\n", encoding="utf-8")
        print(f"wrote {path}")


def coverage(S: dict) -> str:
    return f"{S['cov_total']:.1f}%" if S["cov_total"] is not None else "N/A"


# --------------------------------------------------------------------------- assets
def banner(S: dict) -> None:
    g = SVG(1200, 312)
    g.muffin(52, 48, 9)
    g.text(232, 118, "MUFFIN", p=10)
    g.text(604, 118, "v0.1", p=3, color=ORANGE)
    g.text(232, 156, "SAFETY AND MEMORY RUNTIME", p=3, color=ORANGE)
    g.text(232, 184, "FOR AI AGENTS")
    for i, (label, color) in enumerate((
        (f"{S['passed']}/{S['n_tests']} TESTS", WHITE),
        (f"{coverage(S)} COVERAGE", ORANGE),
        ("0 DEPENDENCIES", ORANGE),
    )):
        g.text(1144, 68 + i * 30, label, color=color, anchor="end")
    steps = [("DECIDE", WHITE), ("CHECK", ORANGE), ("ACT", WHITE), ("REMEMBER", ORANGE), ("TRACE", ORANGE)]
    for i, (label, color) in enumerate(steps):
        x = 48 + i * 228
        g.node(x, 212, 180, 52, [(label, color)], border=color)
        if i < len(steps) - 1:
            g.arrow_r(x + 184, 238, x + 224)
    g.save("banner.svg")


def flow(S: dict) -> None:
    g = SVG(1200, 600, "RUNTIME.STEP() FLOWCHART")
    g.node(44, 116, 220, 48, [("RAW_INPUT", WHITE)])
    g.arrow_d(154, 166, 204)
    g.node(44, 206, 220, 104, [("PERCEIVE()", WHITE), ("UPDATE_BELIEFS()", WHITE), ("DECIDE()+COPY", ORANGE)])

    g.arrow_d(100, 312, 372, ORANGE)
    g.text(112, 346, "EXCEPTION", color=ORANGE)
    g.node(44, 374, 168, 52, [("STATE.FAILED", ORANGE)], border=ORANGE, shadow=ORANGE)

    # decide() returned None: recorded before any safety check
    g.rect(242, 312, 4, 162, WHITE)
    g.arrow_r(242, 472, 318)
    g.text(256, 346, "NONE")
    g.node(320, 446, 356, 60, [("TRACE 'NO_ACTION'", WHITE), ("TRACE ERROR: FAILED", ORANGE)])

    g.arrow_r(266, 258, 318, ORANGE)
    g.px_box(320, 116, 356, 302, border=ORANGE, shadow=ORANGE)
    g.text(498, 146, "SAFETYLAYER.CHECK()", color=ORANGE, anchor="middle")
    g.rect(336, 158, 324, 4, ORANGE)
    for i, c in enumerate((
        "1. KILL SWITCH OFF?", "2. POLICY EXISTS?", "3. ACTION VALID?", "4. ACTION ALLOWED?",
        "5. WITHIN BUDGET?", "6. UNDER RATE LIMIT?", "7. PARAM RULES OK?", "8. CONSTRAINTS OK?",
    )):
        g.text(340, 190 + i * 30, c)

    g.arrow_r(680, 190, 734)
    g.text(707, 176, "YES", anchor="middle")
    g.node(736, 154, 200, 72, [("KILL RE-CHECK", WHITE), ("TRACE INTENT", ORANGE)])
    g.arrow_r(940, 190, 974)
    g.node(976, 154, 180, 72, [("AGENT.ACT()", WHITE), ("ERROR: UNKNOWN", ORANGE)])
    g.arrow_d(1066, 228, 290, ORANGE)
    g.node(976, 292, 180, 72, [("SAFETY.COMMIT", ORANGE), ("MEMORY + TRACE", WHITE)], border=ORANGE)

    g.arrow_r(680, 328, 734, ORANGE)
    g.text(707, 314, "NO", color=ORANGE, anchor="middle")
    g.node(736, 292, 200, 72, [("BLOCKED", ORANGE), ("MEMORY + TRACE", WHITE)], border=ORANGE, shadow=ORANGE)

    g.node(44, 526, 1108, 36, [("ROLLBACK: STATE + MEMORY ONLY. SPENT BUDGET IS NEVER REFUNDED", ORANGE)])
    g.save("flow.svg")


def kpis(S: dict) -> None:
    g = SVG(1200, 210)
    done = sum(r[2] for r in S["roadmap"])
    total = sum(r[2] + r[3] for r in S["roadmap"])
    p50 = statistics.median(S["lat_samples"])
    cards = [
        (f"{sum(S['loc'].values()):,}", "LINES OF CODE", WHITE),
        (f"{S['passed']}/{S['n_tests']}", "TESTS PASSING", ORANGE),
        (coverage(S), "LINE COVERAGE", WHITE),
        (f"{p50:.1f}US", "CHECK P50", ORANGE),
        (f"{S['step_us']:.0f}US", "FULL STEP", WHITE),
        (f"{done}/{total}", "ROADMAP DONE", ORANGE),
    ]
    for i, (big, label, color) in enumerate(cards):
        x = 32 + i * 190
        g.px_box(x, 30, 176, 144, border=color, shadow=color if color != WHITE else ORANGE)
        g.rect(x + 4, 34, 168, 12, color)
        g.text(x + 88, 108, big, p=4 if len(big) <= 7 else 3, color=color, anchor="middle")
        g.text(x + 88, 148, label, anchor="middle")
    g.save("kpis.svg")


def code_map(S: dict) -> None:
    loc = dict(sorted(S["loc"].items(), key=lambda kv: -kv[1]))
    total = sum(loc.values())
    g = SVG(1200, 120 + 34 * len(loc), f"LINES PER MODULE (TOTAL {total:,})")
    for i, (name, n) in enumerate(loc.items()):
        y = 90 + i * 34
        bw = int(n / max(loc.values()) * 680)
        color = ORANGE if n >= 200 else WHITE
        g.text(250, y + 18, f"{name}.py", anchor="end")
        g.bar(270, y + 2, bw, 18, color)
        g.text(270 + max(bw, 12) + 16, y + 18, f"{n} ({n / total * 100:.0f}%)", color=color)
    g.save("code_map.svg")


def quality(S: dict) -> None:
    g = SVG(1200, 440, f"TESTS AND COVERAGE ({S['passed']}/{S['n_tests']}, {coverage(S)})")
    g.text(40, 104, "TESTS PER FILE", color=ORANGE)
    tests = sorted(S["tests"].items(), key=lambda kv: -kv[1])
    for i, (name, n) in enumerate(tests):
        y = 122 + i * 32
        bw = int(n / max(v for _, v in tests) * 300)
        g.text(196, y + 17, name.replace("test_", ""), anchor="end")
        g.bar(210, y + 2, bw, 16, WHITE)
        g.text(210 + bw + 12, y + 17, str(n), color=ORANGE)
    g.rect(598, 90, 4, 312, WHITE)
    g.text(632, 104, "COVERAGE PER MODULE", color=ORANGE)
    for i, (name, pct) in enumerate(sorted(S["cov"].items(), key=lambda kv: -kv[1])):
        y = 120 + i * 31
        bw = int(pct / 100 * 290)
        color = WHITE if pct >= 90 else ORANGE
        g.text(780, y + 16, name, anchor="end")
        g.bar(796, y + 2, bw, 14, color)
        g.text(796 + bw + 12, y + 16, f"{pct:.0f}%", color=color)
    g.save("quality.svg")


def latency(S: dict) -> None:
    g = SVG(1200, 410, f"LATENCY (PYTHON {S['py_version']}, BEST OF 3)")
    samples = S["lat_samples"]
    p50, p99 = statistics.median(samples), percentile(samples, 99)
    lo, hi = min(samples), percentile(samples, 99.5)
    span = max(hi - lo, 1e-6)
    counts = [0] * 25
    for v in samples:
        if v <= hi:
            counts[min(24, int((v - lo) / span * 25))] += 1
    g.text(40, 104, f"CHECK() P50 {p50:.1f}US", color=ORANGE)
    g.text(560, 104, f"P99 {p99:.0f}US", color=ORANGE, anchor="end")
    g.rect(52, 344, 508, 4, WHITE)
    for i, c in enumerate(counts):
        if c:
            h = max(4, int(c / max(counts) * 216) // 4 * 4)  # snap to the pixel grid
            over = lo + (i + 0.5) / 25 * span >= p99
            g.rect(56 + i * 20, 344 - h, 16, h, ORANGE if over else WHITE)
    g.text(52, 372, f"{lo:.0f}US")
    g.text(560, 372, f"{hi:.0f}US", anchor="end")
    g.text(632, 104, "MEDIAN, LOWER IS BETTER", color=ORANGE)
    rows = [
        ("CHECK, 3 RULES", statistics.median(S["lat"][3]), WHITE),
        ("CHECK, 8 RULES", statistics.median(S["lat"][8]), WHITE),
        ("CHECK, 23 RULES", statistics.median(S["lat"][23]), ORANGE),
        ("FULL STEP", S["step_us"], ORANGE),
    ]
    for i, (label, val, color) in enumerate(rows):
        y = 134 + i * 60
        bw = int(val / max(v for _, v, _ in rows) * 390)
        g.text(632, y + 14, label)
        g.bar(632, y + 24, bw, 18, color)
        g.text(632 + max(bw, 12) + 14, y + 40, f"{val:.1f}US" if val < 20 else f"{val:.0f}US", color=color)
    g.save("latency.svg")


def owasp(S: dict) -> None:
    cnt = Counter(st for _, _, st in S["owasp"])
    g = SVG(1200, 500, "OWASP AGENTIC TOP 10 (2026)")
    g.text(1144, 54, f"PARTIAL {cnt['Partial']}  NONE {cnt['None']}  N/A {cnt['N/A']}", color=ORANGE, anchor="end")
    colors = {"Partial": ORANGE, "None": WHITE, "N/A": WHITE}
    for i, (aid, name, st) in enumerate(S["owasp"]):
        y, color = 88 + i * 38, colors[st]
        g.px_box(40, y, 1112, 30, border=color)
        g.rect(44, y + 4, 12, 22, color)
        g.text(72, y + 22, aid, color=color)
        g.text(160, y + 22, name)
        g.text(1136, y + 22, st, color=color, anchor="end")
    g.save("owasp.svg")


def roadmap(S: dict) -> None:
    done = sum(r[2] for r in S["roadmap"])
    total = sum(r[2] + r[3] for r in S["roadmap"])
    most = max(d + o for _, _, d, o in S["roadmap"])
    g = SVG(1200, 340, f"ROADMAP ({done}/{total} MILESTONES DONE)")
    for i, (stage, name, d, o) in enumerate(S["roadmap"]):
        y = 92 + i * 44
        t = d + o
        g.text(40, y + 22, f"STAGE {stage}: {name[:24]}")
        # one block per milestone: filled = done, outlined = open
        cell = 500 // most
        for k in range(t):
            g.px_box(480 + k * cell, y + 4, cell - 4, 24, border=ORANGE if k < d else WHITE,
                     fill=ORANGE if k < d else BLACK)
        g.text(1144, y + 22, f"{d}/{t}", color=ORANGE if d else WHITE, anchor="end")
    g.save("roadmap.svg")


def limits(S: dict) -> None:
    order = [("Medium", ORANGE), ("Low-Medium", WHITE), ("Low", WHITE), ("Fixed", ORANGE), ("n/a", WHITE)]
    rows = [(k, S["limits"][k], c) for k, c in order if S["limits"].get(k, 0)]
    g = SVG(1200, 310, f"KNOWN LIMITATIONS (TOTAL {sum(v for _, v, _ in rows)})")
    for i, (label, val, color) in enumerate(rows):
        y = 90 + i * 38
        bw = int(val / max(v for _, v, _ in rows) * 780)
        g.text(220, y + 20, label, anchor="end")
        g.bar(244, y + 4, bw, 20, color)
        g.text(244 + max(bw, 12) + 16, y + 20, str(val), color=color)
    g.save("limitations.svg")


def main() -> None:
    S = measure()
    for fn in (banner, flow, kpis, code_map, quality, latency, owasp, roadmap, limits):
        fn(S)
    print(json.dumps({
        "python": S["py_version"],
        "loc": sum(S["loc"].values()),
        "tests": S["n_tests"],
        "passed": S["passed"],
        "failed": S["failed"],
        "coverage": round(S["cov_total"], 2) if S["cov_total"] is not None else None,
        "check_p50_us": round(statistics.median(S["lat_samples"]), 2),
        "check_p99_us": round(percentile(S["lat_samples"], 99), 2),
        "step_us": round(S["step_us"], 2),
        "roadmap_done": sum(r[2] for r in S["roadmap"]),
        "roadmap_total": sum(r[2] + r[3] for r in S["roadmap"]),
    }, indent=2))


if __name__ == "__main__":
    main()
