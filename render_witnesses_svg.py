"""Render the 2-panel SVG of the two 4-piece Z3 counterexample witnesses."""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD_PATH = os.path.join(HERE, "data", "board.json")
OUT_SVG = os.path.join(HERE, "docs", "z3_witnesses.svg")

with open(BOARD_PATH, encoding="utf-8") as fp:
    SQUARES = json.load(fp)

FILES = "abcdefgh"
VEC = {"N": (0, -1), "NE": (1, -1), "E": (1, 0), "SE": (1, 1),
       "S": (0, 1), "SW": (-1, 1), "W": (-1, 0), "NW": (-1, -1)}

SQ = 38.0
ARM = 0.36
f = lambda v: f"{v:.1f}"


def runs(steps):
    out = []
    for s in steps:
        if out and out[-1][0] == s:
            out[-1][1] += 1
        else:
            out.append([s, 1])
    return out


def sq_center(ox, oy, sq_name):
    ci = FILES.index(sq_name[0])
    r = int(sq_name[1])
    return ox + (ci + 0.5) * SQ, oy + (8 - r + 0.5) * SQ


def star_pts(x, y, R, r, n=5):
    pts = [
        (x + (R if i % 2 == 0 else r) * math.sin(i * math.pi / n),
         y - (R if i % 2 == 0 else r) * math.cos(i * math.pi / n))
        for i in range(2 * n)
    ]
    return " ".join(f"{f(a)},{f(b)}" for a, b in pts)


def draw_piece(x, y, side, kind):
    bg, fg, stroke = ("#ffffff", "#111827", "#111827") if side == "W" else ("#1f2937", "#ffffff", "#000000")
    out = [f'<circle cx="{f(x)}" cy="{f(y)}" r="12.5" fill="{bg}" stroke="{stroke}" stroke-width="1.8"/>']
    if kind == "FO":
        out.append(f'<polygon points="{star_pts(x, y, 7.8, 3.3)}" fill="{fg}"/>')
    elif kind == "O":
        out.append(f'<polygon points="{f(x)},{f(y-7)} {f(x+5.2)},{f(y)} {f(x)},{f(y+7)} {f(x-5.2)},{f(y)}" fill="{fg}"/>')
    else:
        out.append(f'<circle cx="{f(x)}" cy="{f(y)}" r="3.4" fill="{fg}"/>')
    return "\n".join(out)


def draw_panel(ox, oy, title, subtitle, highlights, arrows, pieces, verdict1, verdict2):
    W = 8 * SQ
    o = [
        f'<text x="{f(ox)}" y="{f(oy - 32)}" font-family="Helvetica, Arial, sans-serif" font-size="14" font-weight="bold" fill="#0f172a">{title}</text>',
        f'<text x="{f(ox)}" y="{f(oy - 14)}" font-family="Helvetica, Arial, sans-serif" font-size="11" fill="#475569">{subtitle}</text>',
        f'<rect x="{f(ox)}" y="{f(oy)}" width="{f(W)}" height="{f(W)}" fill="#faf8f5" stroke="#334155" stroke-width="1.5"/>',
    ]
    for sq_name, color in highlights.items():
        ci = FILES.index(sq_name[0])
        r = int(sq_name[1])
        rx, ry = ox + ci * SQ, oy + (8 - r) * SQ
        o.append(f'<rect x="{f(rx)}" y="{f(ry)}" width="{f(SQ)}" height="{f(SQ)}" fill="{color}"/>')

    o.append('<g stroke="#cbd5e1" stroke-width="0.8">')
    for i in range(1, 8):
        o.append(f'<line x1="{f(ox + i * SQ)}" y1="{f(oy)}" x2="{f(ox + i * SQ)}" y2="{f(oy + W)}"/>')
        o.append(f'<line x1="{f(ox)}" y1="{f(oy + i * SQ)}" x2="{f(ox + W)}" y2="{f(oy + i * SQ)}"/>')
    o.append('</g>')

    o.append('<g font-family="Helvetica, Arial, sans-serif" font-size="10" fill="#64748b" text-anchor="middle">')
    for i in range(8):
        o.append(f'<text x="{f(ox + (i + 0.5) * SQ)}" y="{f(oy + W + 14)}">{FILES[i]}</text>')
        o.append(f'<text x="{f(ox - 10)}" y="{f(oy + (i + 0.5) * SQ + 3.5)}">{8 - i}</text>')
    o.append('</g>')

    L = ARM * SQ
    for ci, col in enumerate(FILES):
        for r in range(1, 9):
            name = f"{col}{r}"
            cx, cy = sq_center(ox, oy, name)
            active = name in pieces or name in highlights
            col_stroke = "#64748b" if active else "#cbd5e1"
            o.append(f'<circle cx="{f(cx)}" cy="{f(cy)}" r="2.2" fill="{col_stroke}"/>')
            for arm in SQUARES[name]:
                x, y = cx, cy
                poly = [(x, y)]
                for d, n in runs(arm):
                    dx, dy = VEC[d]
                    for k in range(1, n + 1):
                        px, py = x + dx * L * k / n, y + dy * L * k / n
                        o.append(f'<circle cx="{f(px)}" cy="{f(py)}" r="1.3" fill="{col_stroke}"/>')
                    x, y = x + dx * L, y + dy * L
                    poly.append((x, y))
                pts = " ".join(f"{f(a)},{f(b)}" for a, b in poly)
                o.append(f'<polyline points="{pts}" fill="none" stroke="{col_stroke}" stroke-width="0.9"/>')

    for wp_list, color, dash in arrows:
        pts = [sq_center(ox, oy, s) for s in wp_list]
        pts_str = " ".join(f"{f(a)},{f(b)}" for a, b in pts)
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
        o.append(f'<polyline points="{pts_str}" fill="none" stroke="{color}" stroke-width="3.0" stroke-linecap="round" stroke-linejoin="round" opacity="0.85"{dash_attr}/>')

    for sq_name, (side, kind) in pieces.items():
        cx, cy = sq_center(ox, oy, sq_name)
        o.append(draw_piece(cx, cy, side, kind))

    by = oy + W + 26
    o.append(f'<rect x="{f(ox)}" y="{f(by)}" width="{f(W + 12)}" height="46" rx="5" fill="#f1f5f9" stroke="#cbd5e1" stroke-width="1"/>')
    o.append(f'<text x="{f(ox + 8)}" y="{f(by + 18)}" font-family="Helvetica, Arial, sans-serif" font-size="10.2" font-weight="bold" fill="#9a3412">{verdict1}</text>')
    o.append(f'<text x="{f(ox + 8)}" y="{f(by + 36)}" font-family="Helvetica, Arial, sans-serif" font-size="10.2" font-weight="bold" fill="#1d4ed8">{verdict2}</text>')
    return "\n".join(o)


def build_svg():
    os.makedirs(os.path.dirname(OUT_SVG), exist_ok=True)
    W_TOTAL, H_TOTAL = 750, 480
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W_TOTAL}" height="{H_TOTAL}" viewBox="0 0 {W_TOTAL} {H_TOTAL}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<text x="28" y="24" font-family="Helvetica, Arial, sans-serif" font-size="12" fill="#334155">'
        'Schada Z3 Spec Witnesses (QF_FD, &lt; 0.8 s) — ★ Field Officer (jumps friendly, cannot land on friendly) · ● Pawn · ◆ Officer</text>',
        draw_panel(
            ox=28, oy=78,
            title="1. Inter-Spec Divergence (Z3: 457 ms)",
            subtitle="wFO@h6 blocked only by own landing pawns (e3, f6)",
            highlights={"h6": "#dbeafe", "e3": "#fef3c7", "f6": "#fef3c7", "g7": "#dcfce7"},
            arrows=[
                (["h6", "g6", "f6"], "#d97706", "5,4"),
                (["h6", "g5", "f4", "e3"], "#d97706", "5,4"),
                (["f6", "g7"], "#16a34a", ""),
            ],
            pieces={"h6": ("W", "FO"), "e3": ("W", "P"), "f6": ("W", "P"), "f7": ("B", "O")},
            verdict1="schada.org ('0 legal high-piece moves'): GAME ENDS",
            verdict2="C&amp;K ('friendly block, wP f6→g7 frees h6'): CONTINUES",
        ),
        draw_panel(
            ox=378, oy=78,
            title="2. Formalization Split: Joint Blockage (Z3: 767 ms)",
            subtitle="wFO@h4: arm h3 friendly-blocked, bent arm f5 enemy-blocked",
            highlights={"h4": "#dbeafe", "h3": "#fef3c7", "f4": "#fee2e2", "g2": "#dcfce7"},
            arrows=[
                (["h4", "h3"], "#d97706", "5,4"),
                (["h4", "g4", "f4", "f5"], "#dc2626", "5,4"),
                (["h3", "g2"], "#16a34a", ""),
            ],
            pieces={"h4": ("W", "FO"), "h3": ("W", "P"), "f4": ("B", "P"), "h5": ("B", "FO")},
            verdict1="Reading A ('removing enemy unblocks f5'): GAME ENDS",
            verdict2="Reading B ('still blocked ignoring friendly'): CONTINUES",
        ),
        "</svg>",
    ]
    with open(OUT_SVG, "w", encoding="utf-8") as fp:
        fp.write("\n".join(svg))
    print("Wrote", OUT_SVG)


if __name__ == "__main__":
    build_svg()
