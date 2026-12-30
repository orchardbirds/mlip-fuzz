"""Generate a crisp, publication-style SVG heatmap of the 8-model ecosystem scorecard."""

from __future__ import annotations

import json
from pathlib import Path
from collections import defaultdict

ORACLES = [
    ("representation", "Representation\nSE(3) / O(3) / Cell"),
    ("conservation", "Conservation\nF & σ Gradients"),
    ("symmetry", "Symmetry\nWyckoff & Relax"),
    ("dissociation", "Dissociation\nAdditivity & Wall"),
    ("locality", "Locality\n60 Å & 1/N ZBL"),
]


def _cell_style(findings: list[dict]) -> tuple[str, str, str, str]:
    """Return (bg_hex, border_hex, text_hex, label) for one (model, oracle) cell."""
    n_pass = sum(1 for f in findings if f["status"] == "PASS")
    n_warn = sum(1 for f in findings if f["status"] == "WARN")
    n_fail = sum(1 for f in findings if f["status"] == "FAIL")
    total = len(findings)
    if total == 0:
        return ("#f1f5f9", "#cbd5e1", "#64748b", "—")
    if n_fail == 0 and n_warn == 0:
        return ("#dcfce7", "#86efac", "#166534", f"{n_pass}/{total} PASS")
    if n_fail == 0 and n_warn > 0:
        return ("#fef9c3", "#fde047", "#854d0e", f"{n_warn} WARN")
    if n_fail <= 2:
        return ("#fee2e2", "#fca5a5", "#991b1b", f"{n_fail} FAIL")
    return ("#fecaca", "#ef4444", "#7f1d1d", f"{n_fail} FAIL")


def render_svg(scorecard_json: Path, out_svg: Path) -> None:
    data = json.loads(scorecard_json.read_text())
    models: list[str] = data["models"]
    findings: list[dict] = data["findings"]

    by_mo: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for f in findings:
        if f["oracle"] != "differential":
            by_mo[(f["model"], f["oracle"])].append(f)

    # Sort models by total single-model FAIL ascending, then WARN ascending
    def sort_key(m: str) -> tuple[int, int, str]:
        fails = sum(1 for o, _ in ORACLES for f in by_mo[(m, o)] if f["status"] == "FAIL")
        warns = sum(1 for o, _ in ORACLES for f in by_mo[(m, o)] if f["status"] == "WARN")
        return (fails, warns, m)

    models_sorted = sorted(models, key=sort_key)

    left_w = 215
    col_w = 132
    total_col_w = 88
    row_h = 44
    header_h = 84
    footer_h = 46
    pad_x = 20

    width = pad_x * 2 + left_w + col_w * len(ORACLES) + total_col_w
    height = header_h + row_h * len(models_sorted) + footer_h

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="mlip-fuzz 8-Model Physical Invariants Scorecard">',
        "<defs>",
        '  <style>',
        '    .bg { fill: #ffffff; }',
        '    .title { font: 700 16px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; fill: #0f172a; }',
        '    .subtitle { font: 400 11.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; fill: #475569; }',
        '    .col-hdr { font: 700 11.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; fill: #1e293b; text-anchor: middle; }',
        '    .col-sub { font: 400 10px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; fill: #64748b; text-anchor: middle; }',
        '    .model { font: 600 12.5px ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; fill: #0f172a; }',
        '    .cell-txt { font: 700 11.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; text-anchor: middle; }',
        '    .tot-txt { font: 700 12.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; text-anchor: middle; }',
        '    .legend { font: 500 10.5px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; fill: #475569; }',
        '  </style>',
        "</defs>",
        f'<rect class="bg" x="0" y="0" width="{width}" height="{height}" rx="12" stroke="#e2e8f0" stroke-width="1.5"/>',
        f'<text class="title" x="{pad_x}" y="28">mlip-fuzz: Cross-Ecosystem uMLIP Physical Invariants Scorecard</text>',
        f'<text class="subtitle" x="{pad_x}" y="46">{len(models_sorted)} pretrained models across 6 uMLIP families · {len(findings):,} zero-DFT checks · Apple M3 CPU (seed=42)</text>',
    ]

    # Column headers
    for ci, (_, label) in enumerate(ORACLES):
        cx = pad_x + left_w + ci * col_w + col_w / 2
        line1, line2 = label.split("\n")
        parts.append(f'<text class="col-hdr" x="{cx:.1f}" y="66">{line1}</text>')
        parts.append(f'<text class="col-sub" x="{cx:.1f}" y="79">{line2}</text>')

    tot_cx = pad_x + left_w + len(ORACLES) * col_w + total_col_w / 2
    parts.append(f'<text class="col-hdr" x="{tot_cx:.1f}" y="66">Total</text>')
    parts.append(f'<text class="col-sub" x="{tot_cx:.1f}" y="79">FAILs</text>')

    # Rows
    for ri, m in enumerate(models_sorted):
        y = header_h + ri * row_h
        if ri % 2 == 1:
            parts.append(f'<rect x="{pad_x - 6}" y="{y}" width="{width - 2*pad_x + 12}" height="{row_h}" fill="#f8fafc" rx="6"/>')

        parts.append(f'<text class="model" x="{pad_x}" y="{y + 27}">{m}</text>')

        total_fail = 0
        for ci, (o_key, _) in enumerate(ORACLES):
            fs = by_mo[(m, o_key)]
            total_fail += sum(1 for f in fs if f["status"] == "FAIL")
            bg, border, fg, text = _cell_style(fs)
            x = pad_x + left_w + ci * col_w + 5
            cw = col_w - 10
            parts.append(
                f'<rect x="{x}" y="{y + 6}" width="{cw}" height="{row_h - 12}" rx="6" fill="{bg}" stroke="{border}" stroke-width="1"/>'
            )
            parts.append(
                f'<text class="cell-txt" x="{x + cw/2:.1f}" y="{y + 26}" fill="{fg}">{text}</text>'
            )

        # Total FAIL badge
        if total_fail == 0:
            t_bg, t_fg = "#166534", "#ffffff"
        elif total_fail <= 3:
            t_bg, t_fg = "#d97706", "#ffffff"
        else:
            t_bg, t_fg = "#dc2626", "#ffffff"
        bx = pad_x + left_w + len(ORACLES) * col_w + 16
        bw = total_col_w - 32
        parts.append(f'<rect x="{bx}" y="{y + 8}" width="{bw}" height="{row_h - 16}" rx="12" fill="{t_bg}"/>')
        parts.append(f'<text class="tot-txt" x="{bx + bw/2:.1f}" y="{y + 26}" fill="{t_fg}">{total_fail}</text>')

    # Legend footer
    fy = height - 18
    legend_items = [
        ("#dcfce7", "#86efac", "All PASS"),
        ("#fef9c3", "#fde047", "WARN only (0 FAIL)"),
        ("#fee2e2", "#fca5a5", "1–2 FAIL"),
        ("#fecaca", "#ef4444", "3+ FAIL"),
    ]
    lx = pad_x
    for bg, border, lbl in legend_items:
        parts.append(f'<rect x="{lx}" y="{fy - 10}" width="12" height="12" rx="3" fill="{bg}" stroke="{border}"/>')
        parts.append(f'<text class="legend" x="{lx + 18}" y="{fy}">{lbl}</text>')
        lx += 135

    parts.append(
        f'<text class="legend" x="{width - pad_x}" y="{fy}" text-anchor="end">github.com/orchardbirds/mlip-fuzz</text>'
    )
    parts.append("</svg>")
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    out_svg.write_text("\n".join(parts) + "\n")
    print(f"Rendered SVG heatmap to {out_svg}")


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    render_svg(
        root / "benchmarks" / "ecosystem_scorecard.json",
        root / "benchmarks" / "scorecard_heatmap.svg",
    )
