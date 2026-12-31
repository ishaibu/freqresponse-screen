"""Network map of the IEEE 39-bus case (shared one-line layout).

Bus positions come from data/layout_ieee39.yaml, the same drawing used by
IBR-FaultScreen. Generator buses are squares, other buses circles, and
transformers dashed lines. Which units are IBRs and where the event is are set
by the dashboard script, using shapes and text as well as color.
"""

from __future__ import annotations

import functools
from importlib.resources import files

import yaml

from .case import read_case

W, H, PAD = 900, 600, 34


@functools.lru_cache(maxsize=1)
def positions() -> dict[int, tuple[float, float]]:
    text = files("freqresponse_screen").joinpath("data", "layout_ieee39.yaml").read_text("utf-8")
    return {int(k): (float(v[0]), float(v[1])) for k, v in yaml.safe_load(text)["positions"].items()}


def edges() -> list[tuple[int, int, bool]]:
    lines = read_case()["Line"]
    out = []
    for _, r in lines.iterrows():
        trans = bool(r.get("trans", 0)) if "trans" in lines.columns else False
        out.append((int(r["bus1"]), int(r["bus2"]), trans))
    return out


def render_svg() -> str:
    pos = positions()
    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    sx = (W - 2 * PAD) / (max(xs) - min(xs))
    sy = (H - 2 * PAD) / (max(ys) - min(ys))
    s = min(sx, sy)
    ox = (W - s * (max(xs) - min(xs))) / 2
    oy = (H - s * (max(ys) - min(ys))) / 2
    px = {b: (ox + (x - min(xs)) * s, oy + (y - min(ys)) * s) for b, (x, y) in pos.items()}
    case = read_case()
    gen_buses = {int(b) for b in case["GENROU"]["bus"]}
    out = [f"<svg class='netmap' viewBox='0 0 {W} {H}' role='img' "
           "xmlns='http://www.w3.org/2000/svg' aria-labelledby='nm-title'>"
           "<title id='nm-title'>IEEE 39-bus network map: event location and units replaced "
           "by IBRs</title><g class='edges'>"]
    eds = edges()
    step = min(16.0, 640.0 / max(len(eds), 1))
    for i, (a, b, tr) in enumerate(eds):
        (x1, y1), (x2, y2) = px[a], px[b]
        dash = " stroke-dasharray='5 4'" if tr else ""
        out.append(f"<line x1='{x1:.1f}' y1='{y1:.1f}' x2='{x2:.1f}' y2='{y2:.1f}' class='edge'"
                   f"{dash} style='animation-delay:{i * step:.0f}ms'/>")
    out.append("</g><g class='buses'>")
    for i, b in enumerate(sorted(px)):
        x, y = px[b]
        delay = f"animation-delay:{300 + i * 18:.0f}ms"
        if b in gen_buses:
            shape = (f"<rect x='{x - 10:.1f}' y='{y - 10:.1f}' width='20' height='20' rx='2' "
                     f"class='node gen' style='{delay}'/>")
            kind = "generator bus"
        else:
            shape = f"<circle cx='{x:.1f}' cy='{y:.1f}' r='7' class='node' style='{delay}'/>"
            kind = "bus"
        # sym: the result symbol (✓ ! ✕) in the "if each unit trips" and "bus voltage" modes
        # (moved in from the right edge, so that a value next to it is not cut off)
        sym = f"<text x='{min(x + 14, W - 56):.1f}' y='{y + (22 if x + 14 <= W - 56 else 26):.1f}' class='sym'></text>"
        out.append(f"<g class='bus{' unit' if b in gen_buses else ''}' data-bus='{b}' "
                   f"data-x='{x:.1f}' data-y='{y:.1f}' tabindex='0' role='button'>"
                   f"<circle cx='{x:.1f}' cy='{y:.1f}' r='16' class='hit'/>"
                   f"<circle cx='{x:.1f}' cy='{y:.1f}' r='14' class='halo'/>{shape}"
                   f"<text x='{x + 12:.1f}' y='{y - 11:.1f}' class='num'>{b}</text>"
                   f"<text x='{x:.1f}' y='{y + 3.5:.1f}' class='tag' text-anchor='middle'></text>{sym}"
                   f"<title>Bus {b} ({kind})</title></g>")
    out.append("</g><g class='batt'></g></svg>")
    return "".join(out)
