"""Original SVG charts. No third-party image assets."""

from __future__ import annotations

from pipeline.narrate import pct_table


def histogram_svg(bins: list[dict], mean: float, baseline: float, label: str) -> str:
    if not bins:
        return f'<svg role="img" aria-label="{_esc(label)}" viewBox="0 0 640 220"></svg>'
    width, height = 640, 280
    left, right, top, bottom = 36, 16, 18, 36
    plot_w = width - left - right
    plot_h = height - top - bottom
    peak = max(b["count"] for b in bins) or 1
    slot = plot_w / len(bins)
    rects = []
    for i, b in enumerate(bins):
        h = 0 if peak == 0 else (b["count"] / peak) * plot_h
        x = left + i * slot + 1
        y = top + plot_h - h
        color = "#0f6e6b" if b["up"] else "#9c3b2e"
        rects.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(slot - 2, 1):.1f}" '
            f'height="{h:.1f}" fill="{color}" rx="2">'
            f'<title>{_esc(pct_table(b["lo"]))} to {_esc(pct_table(b["hi"]))}: {b["count"]}</title>'
            f"</rect>"
        )
    lines = []
    lo = bins[0]["lo"]
    hi = bins[-1]["hi"]
    span = hi - lo or 1

    def xpos(value: float) -> float:
        return left + (value - lo) / span * plot_w

    if lo <= mean <= hi:
        x = xpos(mean)
        lines.append(
            f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + plot_h}" '
            f'stroke="#14202e" stroke-width="2"/>'
        )
    if lo <= baseline <= hi:
        x = xpos(baseline)
        lines.append(
            f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{top + plot_h}" '
            f'stroke="#8a5a12" stroke-width="2" stroke-dasharray="5 4"/>'
        )
    zero = ""
    if lo < 0 < hi:
        x = xpos(0)
        zero = (
            f'<line x1="{x:.1f}" y1="{top + plot_h}" x2="{x:.1f}" y2="{top + plot_h + 6}" '
            f'stroke="#5c564c" stroke-width="1"/>'
        )
    return (
        f'<svg role="img" aria-label="{_esc(label)}" viewBox="0 0 {width} {height}" '
        f'class="chart">'
        f'<rect width="{width}" height="{height}" fill="#fffdf8" rx="12"/>'
        f'<line x1="{left}" y1="{top + plot_h}" x2="{width - right}" y2="{top + plot_h}" '
        f'stroke="#d9d0c0"/>'
        + "".join(rects)
        + "".join(lines)
        + zero
        + "</svg>"
    )


def _esc(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
