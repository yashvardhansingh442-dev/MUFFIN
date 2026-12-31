#!/usr/bin/env python3
"""Generate 4-color pixel-art SVG assets in docs/assets/ from real repository data.

Palette (strictly 4 colors):
    BLACK  = #000000
    WHITE  = #FFFFFF
    ORANGE = #FF6B00
    RED    = #FF1E26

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
RED = "#FF1E26"

FONT = "'Courier New', Courier, monospace"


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


# --------------------------------------------------------------------------- SVG primitives
class SVG:
    def __init__(self, w: int, h: int, bg: str = BLACK) -> None:
        self.w = w
        self.h = h
        self.parts: list[str] = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" shape-rendering="crispEdges">',
            f'<rect x="0" y="0" width="{w}" height="{h}" fill="{bg}"/>',
        ]

    def rect(self, x: int | float, y: int | float, w: int | float, h: int | float,
             fill: str = BLACK, stroke: str | None = None, sw: int = 2) -> None:
        st = f' stroke="{stroke}" stroke-width="{sw}"' if stroke else ""
        self.parts.append(
            f'<rect x="{int(round(x))}" y="{int(round(y))}" '
            f'width="{max(0, int(round(w)))}" height="{max(0, int(round(h)))}" '
            f'fill="{fill}"{st}/>'
        )

    def px_box(self, x: int, y: int, w: int, h: int, border: str = WHITE,
               fill: str = BLACK, shadow: str | None = None, t: int = 4) -> None:
        """Authentic stepped pixel-art box with optional hard offset shadow."""
        if shadow:
            self.rect(x + t, y + t, w, h, fill=shadow)
        self.rect(x + t, y, w - 2 * t, h, fill=border)
        self.rect(x, y + t, w, h - 2 * t, fill=border)
        self.rect(x + t, y + t, w - 2 * t, h - 2 * t, fill=fill)

    def px_bar(self, x: int, y: int, w: int, h: int, color: str, seg: int = 10, gap: int = 2) -> None:
        """Segmented 8-bit bar built from discrete pixel blocks."""
        cx = x
        end = x + w
        while cx < end:
            bw = min(seg, end - cx)
            self.rect(cx, y, bw, h, fill=color)
            cx += seg + gap

    def line(self, x1: int, y1: int, x2: int, y2: int, color: str = WHITE, sw: int = 2) -> None:
        self.parts.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{sw}"/>'
        )

    def arrow_r(self, x1: int, y: int, x2: int, color: str = WHITE, t: int = 4) -> None:
        self.rect(x1, y - t // 2, max(0, x2 - x1 - 2 * t), t, fill=color)
        # pixel arrowhead
        self.rect(x2 - 2 * t, y - 2 * t, t, 4 * t, fill=color)
        self.rect(x2 - t, y - t, t, 2 * t, fill=color)

    def arrow_d(self, x: int, y1: int, y2: int, color: str = WHITE, t: int = 4) -> None:
        self.rect(x - t // 2, y1, t, max(0, y2 - y1 - 2 * t), fill=color)
        self.rect(x - 2 * t, y2 - 2 * t, 4 * t, t, fill=color)
        self.rect(x - t, y2 - t, 2 * t, t, fill=color)

    def text(self, x: int | float, y: int | float, s: str, size: int = 14,
             color: str = WHITE, bold: bool = False, anchor: str = "start") -> None:
        fw = "700" if bold else "400"
        esc = html.escape(s)
        self.parts.append(
            f'<text x="{int(round(x))}" y="{int(round(y))}" font-family="{FONT}" '
            f'font-size="{size}" font-weight="{fw}" fill="{color}" text-anchor="{anchor}">{esc}</text>'
        )

    def pixel_muffin(self, x: int, y: int, p: int = 4) -> None:
        """Tiny 9x9 crisp pixel-art MUFFIN icon (strictly 4 colors)."""
        grid = [
            "....R....",
            "...RRR...",
            "..OOOOO..",
            ".OWWWOWO.",
            "OOOOOOOOO",
            ".WWWWWWW.",
            ".W.W.W.W.",
            "..WWWWW..",
            "..W.W.W..",
        ]
        cmap = {"R": RED, "O": ORANGE, "W": WHITE}
        for r, row in enumerate(grid):
            for c, ch in enumerate(row):
                if ch in cmap:
                    self.rect(x + c * p, y + r * p, p, p, fill=cmap[ch])

    def save(self, name: str) -> None:
        OUT.mkdir(parents=True, exist_ok=True)
        self.parts.append("</svg>")
        path = OUT / name
        path.write_text("\n".join(self.parts) + "\n", encoding="utf-8")
        print(f"wrote {path}")


# --------------------------------------------------------------------------- assets
def banner(S: dict) -> None:
    g = SVG(1200, 260)
    g.px_box(16, 16, 1168, 228, border=WHITE, fill=BLACK, shadow=ORANGE, t=4)
    g.pixel_muffin(52, 46, p=6)
    g.text(124, 82, "MUFFIN", size=44, color=WHITE, bold=True)
    g.text(312, 82, "v0.1", size=18, color=ORANGE, bold=True)
    g.text(124, 112, "SAFETY-AND-MEMORY RUNTIME FOR AI AGENTS (PYTHON / 0 DEPS)", size=14, color=WHITE)

    nodes = [
        (52, 190, "AGENT.DECIDE()", WHITE),
        (282, 120, "ACTION", ORANGE),
        (442, 230, "SAFETYLAYER.CHECK()", RED),
        (712, 170, "AGENT.ACT()", WHITE),
        (922, 226, "MEMORY + TRACE", ORANGE),
    ]
    for nx, nw, label, col in nodes:
        g.px_box(nx, 140, nw, 46, border=col, fill=BLACK, t=3)
        g.text(nx + nw // 2, 169, label, size=13, color=col, bold=True, anchor="middle")
    g.arrow_r(244, 163, 280, WHITE, t=3)
    g.arrow_r(404, 163, 440, ORANGE, t=3)
    g.arrow_r(674, 163, 710, WHITE, t=3)
    g.arrow_r(884, 163, 920, ORANGE, t=3)

    loc_total = sum(S["loc"].values())
    p50 = statistics.median(S["lat_samples"])
    cov = f"{S['cov_total']:.1f}%" if S["cov_total"] is not None else "n/a"
    g.rect(52, 200, 1096, 2, fill=WHITE)
    stats = f"LOC {loc_total:,}  |  TESTS {S['passed']}/{S['n_tests']}  |  COV {cov}  |  CHECK P50 {p50:.1f} US  |  STEP {S['step_us']:.0f} US  |  PY {S['py_version']}"
    g.text(600, 226, stats, size=13, color=WHITE, bold=True, anchor="middle")
    g.save("banner.svg")


def flow(S: dict) -> None:
    g = SVG(1200, 560)
    g.px_box(16, 16, 1168, 528, border=WHITE, fill=BLACK, t=4)
    g.text(44, 56, "RUNTIME.STEP() FLOWCHART", size=22, color=WHITE, bold=True)
    g.text(44, 78, "DEFAULT DENY / FAIL CLOSED / AGENT NEVER EXECUTES DIRECTLY", size=12, color=ORANGE, bold=True)

    # Left: input -> perceive/decide
    g.px_box(44, 128, 196, 48, border=WHITE, fill=BLACK, t=3)
    g.text(142, 157, "RAW_INPUT", size=13, color=WHITE, bold=True, anchor="middle")
    g.arrow_d(142, 178, 212, WHITE, t=3)

    g.px_box(44, 214, 196, 84, border=WHITE, fill=BLACK, t=3)
    g.text(142, 240, "PERCEIVE()", size=12, color=WHITE, bold=True, anchor="middle")
    g.text(142, 260, "UPDATE_BELIEFS()", size=12, color=WHITE, anchor="middle")
    g.text(142, 280, "DECIDE() + COPY", size=12, color=ORANGE, bold=True, anchor="middle")

    # Exception -> FAILED
    g.arrow_d(142, 300, 356, RED, t=3)
    g.text(152, 332, "EXCEPTION", size=11, color=RED, bold=True)
    g.px_box(44, 358, 196, 52, border=RED, fill=BLACK, shadow=RED, t=3)
    g.text(142, 389, "STATE.FAILED", size=13, color=RED, bold=True, anchor="middle")

    # Action -> SafetyLayer
    g.arrow_r(242, 256, 294, ORANGE, t=3)
    g.text(268, 244, "ACT", size=11, color=ORANGE, bold=True, anchor="middle")

    g.px_box(296, 108, 338, 276, border=ORANGE, fill=BLACK, shadow=ORANGE, t=3)
    g.text(465, 134, "SAFETYLAYER.CHECK() [8]", size=13, color=ORANGE, bold=True, anchor="middle")
    g.rect(314, 144, 302, 2, fill=ORANGE)
    checks = [
        "1. KILL SWITCH OFF?",
        "2. POLICY REGISTERED?",
        "3. VALID ACTION & COST >= 0?",
        "4. IN ALLOWED_ACTIONS?",
        "5. SPENT + COST <= BUDGET?",
        "6. UNDER RATE LIMIT WINDOW?",
        "7. PARAM_RULES PASS?",
        "8. CONSTRAINTS PASS?",
    ]
    for i, c in enumerate(checks):
        g.text(318, 172 + i * 26, c, size=12, color=WHITE)

    # None -> no_action
    g.arrow_d(465, 386, 408, WHITE, t=3)
    g.text(274, 434, "IF NONE:", size=11, color=WHITE, bold=True)
    g.px_box(348, 410, 234, 48, border=WHITE, fill=BLACK, t=3)
    g.text(465, 432, "TRACE 'NO_ACTION'", size=12, color=WHITE, bold=True, anchor="middle")
    g.text(465, 448, "(NAN / ERR -> FAILED)", size=10, color=RED, anchor="middle")

    # Allow path
    g.arrow_r(636, 192, 694, WHITE, t=3)
    g.text(665, 178, "ALLOW", size=11, color=WHITE, bold=True, anchor="middle")
    g.px_box(696, 158, 206, 68, border=WHITE, fill=BLACK, t=3)
    g.text(799, 185, "KILL RE-CHECK", size=12, color=WHITE, bold=True, anchor="middle")
    g.text(799, 207, "TRACE 'ACTION_STARTED'", size=11, color=ORANGE, anchor="middle")

    g.arrow_r(904, 192, 954, WHITE, t=3)
    g.px_box(956, 158, 196, 68, border=WHITE, fill=BLACK, t=3)
    g.text(1054, 185, "AGENT.ACT(COPY)", size=12, color=WHITE, bold=True, anchor="middle")
    g.text(1054, 207, "ERR -> UNKNOWN", size=11, color=RED, anchor="middle")

    g.arrow_d(1054, 228, 278, ORANGE, t=3)
    g.px_box(956, 280, 196, 84, border=ORANGE, fill=BLACK, t=3)
    g.text(1054, 306, "SAFETY.COMMIT()", size=12, color=ORANGE, bold=True, anchor="middle")
    g.text(1054, 326, "MEMORY 'ACTION'", size=11, color=WHITE, anchor="middle")
    g.text(1054, 346, "TRACE 'ACTED'", size=11, color=WHITE, anchor="middle")

    # Deny path
    g.arrow_r(636, 316, 694, RED, t=3)
    g.text(665, 302, "DENY", size=11, color=RED, bold=True, anchor="middle")
    g.px_box(696, 280, 206, 72, border=RED, fill=BLACK, shadow=RED, t=3)
    g.text(799, 308, "BLOCKED (NOT RUN)", size=12, color=RED, bold=True, anchor="middle")
    g.text(799, 330, "MEMORY + TRACE 'BLOCKED'", size=10, color=WHITE, anchor="middle")

    # Footer invariant
    g.px_box(44, 478, 1108, 42, border=WHITE, fill=BLACK, t=2)
    g.text(
        598, 504,
        "ROLLBACK: RESTORES STATE + MEMORY  |  NEVER REFUNDS SPENT BUDGET  |  TRACE IS NEVER TRUNCATED",
        size=12, color=ORANGE, bold=True, anchor="middle",
    )
    g.save("flow.svg")


def kpis(S: dict) -> None:
    g = SVG(1200, 210)
    done = sum(r[2] for r in S["roadmap"])
    total = sum(r[2] + r[3] for r in S["roadmap"])
    p50 = statistics.median(S["lat_samples"])
    p99 = percentile(S["lat_samples"], 99)
    cov = f"{S['cov_total']:.1f}%" if S["cov_total"] is not None else "n/a"
    cards = [
        (f"{sum(S['loc'].values()):,}", "NON-BLANK LOC", f"{len(S['loc'])} MODULES", WHITE),
        (f"{S['passed']}/{S['n_tests']}", "TESTS PASSING", f"{S['test_seconds']:.2f}S" if S["test_seconds"] else "N/A", ORANGE),
        (cov, "LINE COVERAGE", "PYTEST-COV", WHITE),
        (f"{p50:.1f} US", "CHECK P50", f"P99 {p99:.0f} US", ORANGE),
        (f"{S['step_us']:.0f} US", "FULL STEP", "CHECK+ACT+LOG", WHITE),
        (f"{done}/{total}", "ROADMAP DONE", "STAGES A-E", RED),
    ]
    cw, gap = 180, 14
    x = 25
    for big, label, sub, col in cards:
        g.px_box(x, 26, cw, 152, border=col, fill=BLACK, shadow=col if col != WHITE else ORANGE, t=3)
        g.rect(x + 3, y := 29, cw - 6, 8, fill=col)
        g.text(x + cw // 2, 96, big, size=24, color=col, bold=True, anchor="middle")
        g.text(x + cw // 2, 130, label, size=11, color=WHITE, bold=True, anchor="middle")
        g.text(x + cw // 2, 152, sub, size=10, color=ORANGE, anchor="middle")
        x += cw + gap
    g.save("kpis.svg")


def code_map(S: dict) -> None:
    loc = dict(sorted(S["loc"].items(), key=lambda kv: -kv[1]))
    total = sum(loc.values())
    maxn = max(loc.values())
    g = SVG(1200, 410)
    g.px_box(16, 16, 1168, 378, border=WHITE, fill=BLACK, t=4)
    g.text(44, 54, f"SOURCE SIZE: NON-BLANK LINES PER MODULE (TOTAL {total:,})", size=19, color=WHITE, bold=True)
    y = 88
    for name, n in loc.items():
        pct = n / total * 100
        bw = max(6, int(n / maxn * 760))
        col = RED if n >= 500 else ORANGE if n >= 200 else WHITE
        g.text(220, y + 16, f"{name}.py", size=14, color=WHITE, bold=True, anchor="end")
        g.px_bar(240, y + 2, bw, 20, col, seg=12, gap=2)
        g.text(240 + bw + 14, y + 16, f"{n} ({pct:.0f}%)", size=13, color=col, bold=True)
        y += 33
    g.save("code_map.svg")


def quality(S: dict) -> None:
    g = SVG(1200, 410)
    g.px_box(16, 16, 1168, 378, border=WHITE, fill=BLACK, t=4)
    g.text(44, 54, f"TESTS & COVERAGE ({S['passed']}/{S['n_tests']} PASSING, {S['cov_total']:.1f}% TOTAL)", size=19, color=WHITE, bold=True)

    # Left: tests per file
    g.text(44, 86, "TEST CASES PER FILE", size=13, color=ORANGE, bold=True)
    t_sorted = sorted(S["tests"].items(), key=lambda kv: -kv[1])
    max_t = max(v for _, v in t_sorted)
    y = 108
    for name, cnt in t_sorted:
        bw = max(6, int(cnt / max_t * 320))
        g.text(192, y + 16, name.replace("test_", ""), size=12, color=WHITE, anchor="end")
        g.px_bar(206, y + 2, bw, 18, WHITE, seg=10, gap=2)
        g.text(206 + bw + 10, y + 16, str(cnt), size=12, color=ORANGE, bold=True)
        y += 34

    g.rect(598, 82, 2, 286, fill=WHITE)

    # Right: coverage per module
    g.text(632, 86, "LINE COVERAGE PER MODULE (%)", size=13, color=ORANGE, bold=True)
    c_sorted = sorted(S["cov"].items(), key=lambda kv: -kv[1])
    y = 104
    for name, pct in c_sorted:
        bw = max(6, int(pct / 100.0 * 310))
        col = WHITE if pct >= 90 else ORANGE if pct >= 80 else RED
        g.text(770, y + 14, name, size=12, color=WHITE, anchor="end")
        g.px_bar(784, y + 1, bw, 16, col, seg=10, gap=2)
        g.text(784 + bw + 10, y + 14, f"{pct:.0f}%", size=12, color=col, bold=True)
        y += 29
    g.save("quality.svg")


def latency(S: dict) -> None:
    g = SVG(1200, 410)
    g.px_box(16, 16, 1168, 378, border=WHITE, fill=BLACK, t=4)
    g.text(44, 54, f"MEASURED LATENCY (PYTHON {S['py_version']}, IN-MEMORY, BEST OF 3 RUNS)", size=18, color=WHITE, bold=True)

    # Left: pixel histogram
    samples = S["lat_samples"]
    p50 = statistics.median(samples)
    p99 = percentile(samples, 99)
    hi = percentile(samples, 99.5)
    bins = 28
    counts = [0] * bins
    lo = min(samples)
    span = max(hi - lo, 1e-6)
    for v in samples:
        if v <= hi:
            idx = min(bins - 1, int((v - lo) / span * bins))
            counts[idx] += 1
    max_c = max(counts) or 1
    g.text(44, 86, f"SAFETYLAYER.CHECK() ({len(samples):,} CALLS, 3 RULES)", size=12, color=ORANGE, bold=True)
    gx, gy, gw, gh = 52, 110, 510, 224
    g.rect(gx, gy, 2, gh, fill=WHITE)
    g.rect(gx, gy + gh, gw, 2, fill=WHITE)
    bar_w = gw // bins
    for i, c in enumerate(counts):
        bh = int((c / max_c) * (gh - 8))
        bx = gx + 4 + i * bar_w
        if bh > 0:
            col = ORANGE if (lo + (i + 0.5) / bins * span) >= p99 else WHITE
            g.rect(bx, gy + gh - bh, max(2, bar_w - 3), bh, fill=col)
    # p50 / p99 markers
    p50_x = gx + int((p50 - lo) / span * gw)
    p99_x = gx + int((p99 - lo) / span * gw)
    g.rect(p50_x, gy, 3, gh, fill=ORANGE)
    g.rect(p99_x, gy, 3, gh, fill=RED)
    g.text(gx + 6, gy + gh + 22, f"{lo:.0f} US", size=11, color=WHITE)
    g.text(gx + gw, gy + gh + 22, f"{hi:.0f} US", size=11, color=WHITE, anchor="end")
    g.text(p50_x, gy - 6, f"P50 {p50:.1f}", size=10, color=ORANGE, bold=True, anchor="middle")
    g.text(p99_x, gy - 6, f"P99 {p99:.0f}", size=10, color=RED, bold=True, anchor="middle")

    # Right: median cost comparison
    g.text(632, 86, "MEDIAN COST (US, LOWER IS BETTER)", size=12, color=ORANGE, bold=True)
    rows = [
        ("CHECK (3 RULES)", statistics.median(S["lat"][3]), WHITE),
        ("CHECK (8 RULES)", statistics.median(S["lat"][8]), WHITE),
        ("CHECK (23 RULES)", statistics.median(S["lat"][23]), ORANGE),
        ("FULL RUNTIME.STEP", S["step_us"], RED),
    ]
    max_v = max(v for _, v, _ in rows)
    y = 132
    for label, val, col in rows:
        bw = max(6, int(val / max_v * 330))
        g.text(632, y + 14, label, size=12, color=WHITE, bold=True)
        g.px_bar(632, y + 26, bw, 22, col, seg=10, gap=2)
        g.text(632 + bw + 12, y + 42, f"{val:.1f} US" if val < 20 else f"{val:.0f} US", size=12, color=col, bold=True)
        y += 60
    g.save("latency.svg")


def owasp(S: dict) -> None:
    cnt = Counter(st for _, _, st in S["owasp"])
    g = SVG(1200, 440)
    g.px_box(16, 16, 1168, 408, border=WHITE, fill=BLACK, t=4)
    g.text(44, 54, "OWASP AGENTIC TOP 10 (2026) SELF-ASSESSMENT", size=19, color=WHITE, bold=True)
    g.text(44, 78, f"PARTIAL: {cnt['Partial']}  |  NONE: {cnt['None']}  |  N/A: {cnt['N/A']}  (PARSED FROM DOCS/REFERENCE.MD)", size=12, color=ORANGE, bold=True)
    cmap = {"Partial": ORANGE, "None": RED, "N/A": WHITE}
    y = 98
    for aid, name, st in S["owasp"]:
        col = cmap[st]
        g.px_box(44, y, 1112, 28, border=col, fill=BLACK, t=2)
        g.rect(46, y + 2, 12, 24, fill=col)
        g.text(72, y + 19, aid, size=13, color=col, bold=True)
        g.text(152, y + 19, name.upper(), size=13, color=WHITE)
        g.text(1136, y + 19, st.upper(), size=12, color=col, bold=True, anchor="end")
        y += 32
    g.save("owasp.svg")


def roadmap(S: dict) -> None:
    done = sum(r[2] for r in S["roadmap"])
    total = sum(r[2] + r[3] for r in S["roadmap"])
    max_t = max(d + o for _, _, d, o in S["roadmap"])
    g = SVG(1200, 340)
    g.px_box(16, 16, 1168, 308, border=WHITE, fill=BLACK, t=4)
    g.text(44, 54, f"ROADMAP PROGRESS ({done}/{total} MILESTONES DONE)", size=19, color=WHITE, bold=True)
    y = 92
    for st, name, d, o in S["roadmap"]:
        t = d + o
        pct = int(round(d / t * 100)) if t else 0
        g.text(44, y + 22, f"STAGE {st}: {name[:24].upper()}", size=13, color=WHITE, bold=True)
        bw_total = max(12, int(t / max_t * 620))
        bw_done = int(d / max_t * 620)
        g.rect(380, y + 4, bw_total, 26, fill=BLACK, stroke=WHITE, sw=2)
        if bw_done > 0:
            g.px_bar(384, y + 8, max(6, bw_done - 8), 18, ORANGE, seg=10, gap=2)
        g.text(380 + bw_total + 16, y + 22, f"{d}/{t} ({pct}%)", size=13, color=ORANGE if d else WHITE, bold=True)
        y += 44
    g.save("roadmap.svg")


def limits(S: dict) -> None:
    order = [("Medium", RED), ("Low-Medium", ORANGE), ("Low", WHITE), ("Fixed", ORANGE), ("n/a", WHITE)]
    rows = [(k, S["limits"][k], c) for k, c in order if S["limits"].get(k, 0)]
    total = sum(v for _, v, _ in rows)
    max_v = max(v for _, v, _ in rows)
    g = SVG(1200, 300)
    g.px_box(16, 16, 1168, 268, border=WHITE, fill=BLACK, t=4)
    g.text(44, 54, f"DOCUMENTED LIMITATIONS BY SEVERITY (TOTAL {total})", size=19, color=WHITE, bold=True)
    y = 88
    for label, val, col in rows:
        bw = max(12, int(val / max_v * 760))
        g.text(220, y + 18, label.upper(), size=14, color=WHITE, bold=True, anchor="end")
        g.px_bar(240, y + 4, bw, 22, col, seg=14, gap=3)
        g.text(240 + bw + 14, y + 20, str(val), size=14, color=col, bold=True)
        y += 38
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
