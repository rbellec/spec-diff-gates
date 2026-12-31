"""Formal specification diffing and counterexample witness generation with Z3.

Demonstrates how lightweight finite-domain SMT queries (QF_FD) catch structural
defects and silent specification contradictions *before* an AI coding agent
picks one interpretation and writes tautological unit tests around it.

Case study: Schada (Jan Boogerd, 1936-1939), a compact 64-square stateful rules
engine where movement is dictated by the pattern drawn on the starting square.

Requirements:
  - Python 3.10+ (standard library only)
  - `z3` binary on PATH (e.g. `brew install z3` or `apt install z3`)

Run:
  python3 verify_specs.py
"""
import json
import os
import subprocess
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
BOARD_PATH = os.path.join(HERE, "data", "board.json")

with open(BOARD_PATH, encoding="utf-8") as f:
    BOARD = json.load(f)

FILES = "abcdefgh"
STEP = {
    "N": (0, 1), "NE": (1, 1), "E": (1, 0), "SE": (1, -1),
    "S": (0, -1), "SW": (-1, -1), "W": (-1, 0), "NW": (-1, 1),
}
ROT = {"N": "S", "S": "N", "E": "W", "W": "E", "NE": "SW", "SW": "NE", "NW": "SE", "SE": "NW"}


def sq_to_idx(sq: str) -> int:
    return (int(sq[1]) - 1) * 8 + FILES.index(sq[0])


def idx_to_sq(idx: int) -> str:
    return f"{FILES[idx % 8]}{idx // 8 + 1}"


PATHS: dict[int, list[tuple[list[int], int]]] = {}
for sq_name, arms in BOARD.items():
    x0, y0 = FILES.index(sq_name[0]), int(sq_name[1]) - 1
    idx0 = y0 * 8 + x0
    PATHS[idx0] = []
    for arm in arms:
        x, y = x0, y0
        seq = []
        for d in arm:
            dx, dy = STEP[d]
            x += dx
            y += dy
            assert 0 <= x < 8 and 0 <= y < 8, f"Path leaves 8x8 board from {sq_name}: {arm}"
            seq.append(y * 8 + x)
        PATHS[idx0].append((seq[:-1], seq[-1]))


def check_board_symmetry() -> None:
    print("=== CHECK 1: Global Symmetry Invariant vs Published Diagram ===")
    # Reintroduce the c6/d6 swap present in the C&K reconstruction PDF
    ck_pdf = dict(BOARD)
    ck_pdf["c6"], ck_pdf["d6"] = ck_pdf["d6"], ck_pdf["c6"]
    bad = []
    for name, arms in ck_pdf.items():
        mate = FILES[7 - FILES.index(name[0])] + str(9 - int(name[1]))
        if sorted([[ROT[s] for s in a] for a in arms]) != sorted(ck_pdf[mate]):
            bad.append(name)
    print(f"  Reference PDF diagram against 180° symmetry property: FAIL on {sorted(bad)} ({64 - len(bad)}/64 valid)")
    ok = all(
        sorted([[ROT[s] for s in a] for a in arms])
        == sorted(BOARD[FILES[7 - FILES.index(name[0])] + str(9 - int(name[1]))])
        for name, arms in BOARD.items()
    )
    print(f"  Corrected board.json against 180° symmetry property:  {'PASS (64/64)' if ok else 'FAIL'}")


def run_z3(extra_assertions: list[str], label: str) -> None:
    # Square state encoding: 0=empty, 1=wP, 2=wO, 3=wFO, 4=bP, 5=bO, 6=bFO
    lines = ["(set-logic QF_FD)"]
    for s in range(64):
        lines.append(f"(declare-const p_{s} Int)")
        lines.append(f"(assert (and (>= p_{s} 0) (<= p_{s} 6)))")

    def count_eq(val: int) -> str:
        return "(+ " + " ".join(f"(ite (= p_{s} {val}) 1 0)" for s in range(64)) + ")"

    for val, lim in [(1, 8), (2, 4), (3, 4), (4, 8), (5, 4), (6, 4)]:
        lines.append(f"(assert (<= {count_eq(val)} {lim}))")

    def white_arm_legal(s: int, kind_val: int, inter: list[int], dst: int, mode: str = "actual") -> str:
        y, dy = s // 8, dst // 8
        if kind_val in (2, 3):
            if y == 7 and dy != 7:
                return "false"  # high pieces in goal rank cannot leave it
            if y > 0 and dy == 0:
                return "false"  # high pieces that left base rank cannot return
        conds = []
        for m in inter:
            if mode == "actual":
                conds.append(f"(<= p_{m} 3)" if kind_val == 3 else f"(= p_{m} 0)")
            elif mode == "no_friendly":
                conds.append(f"(<= p_{m} 3)")
            elif mode == "no_enemy":
                if kind_val != 3:
                    conds.append(f"(or (= p_{m} 0) (>= p_{m} 4))")
        if mode in ("actual", "no_enemy"):
            conds.append(f"(not (and (>= p_{dst} 1) (<= p_{dst} 3)))")
        if mode in ("actual", "no_friendly") and dy == 0:
            conds.append(f"(not (or (= p_{dst} 5) (= p_{dst} 6)))")
        return "true" if not conds else ("(and " + " ".join(conds) + ")")

    def any_white_high_outside_can_move(mode: str) -> str:
        disj = []
        for s in range(56):
            for kind in (2, 3):
                arms_ok = [white_arm_legal(s, kind, inter, dst, mode) for inter, dst in PATHS[s]]
                arms_ok = [a for a in arms_ok if a != "false"]
                if arms_ok:
                    disj.append(f"(and (= p_{s} {kind}) (or {' '.join(arms_ok)}))")
        return "(or " + " ".join(disj) + ")"

    def any_white_pawn_can_move() -> str:
        disj = []
        for s in range(64):
            arms_p = [white_arm_legal(s, 1, inter, dst, "actual") for inter, dst in PATHS[s]]
            disj.append(f"(and (= p_{s} 1) (or {' '.join(arms_p)}))")
        return "(or " + " ".join(disj) + ")"

    w_has_high_out = "(or " + " ".join(f"(or (= p_{s} 2) (= p_{s} 3))" for s in range(56)) + ")"
    b_has_high_out = "(or " + " ".join(f"(or (= p_{s} 5) (= p_{s} 6))" for s in range(8, 64)) + ")"

    lines.append(f"(define-fun w_has_high_out () Bool {w_has_high_out})")
    lines.append(f"(define-fun w_move_actual () Bool {any_white_high_outside_can_move('actual')})")
    lines.append(f"(define-fun w_move_no_friendly () Bool {any_white_high_outside_can_move('no_friendly')})")
    lines.append(f"(define-fun w_move_no_enemy () Bool {any_white_high_outside_can_move('no_enemy')})")
    lines.append(f"(define-fun w_pawn_can_move () Bool {any_white_pawn_can_move()})")
    lines.append(f"(assert {b_has_high_out})")

    lines.append("(define-fun end_schada_org () Bool (and w_has_high_out (not w_move_actual)))")
    lines.append("(define-fun end_ck_strict () Bool (and w_has_high_out (not w_move_no_friendly)))")
    lines.append("(define-fun end_ck_naive () Bool (and w_has_high_out (not w_move_actual) w_move_no_enemy))")

    lines.extend(extra_assertions)
    lines.append("(check-sat)")
    for s in range(64):
        lines.append(f"(get-value (p_{s}))")

    with tempfile.NamedTemporaryFile("w", suffix=".smt2", delete=False) as tf:
        tf.write("\n".join(lines))
        smt_path = tf.name

    try:
        t0 = time.perf_counter()
        res = subprocess.run(["z3", "-smt2", smt_path], capture_output=True, text=True, check=True)
        dt = (time.perf_counter() - t0) * 1000
    finally:
        os.remove(smt_path)

    out = res.stdout.splitlines()
    status = out[0]
    names = {1: "wP", 2: "wO", 3: "wFO", 4: "bP", 5: "bO", 6: "bFO"}
    pieces = []
    if status == "sat":
        for line in out[1:]:
            parts = line.strip("() ").split()
            if len(parts) == 2 and int(parts[1]) != 0:
                idx = int(parts[0].split("_")[1])
                pieces.append((idx_to_sq(idx), names[int(parts[1])]))
    print(f"\n=== {label} ===")
    print(f"  Z3: {status} in {dt:.0f} ms | Witness ({len(pieces)} pieces): {pieces}")
    for sq, kind in pieces:
        idx = sq_to_idx(sq)
        arms_str = [
            idx_to_sq(dst) + (f" via {[idx_to_sq(m) for m in inter]}" if inter else "")
            for inter, dst in PATHS[idx]
        ]
        print(f"    {kind:3s} @ {sq}: geometric arms -> {arms_str}")


def check_smt_divergences() -> None:
    total_pieces = "(+ " + " ".join(f"(ite (> p_{s} 0) 1 0)" for s in range(64)) + ")"
    # Pedagogical readability filters: select 4-piece examples using a Field Officer
    # off the home/goal ranks (3-piece witnesses also exist, e.g. wFO@f2, wP@d4, bFO@a7).
    no_w_officer = "(and " + " ".join(f"(not (= p_{s} 2))" for s in range(64)) + ")"
    no_r1_r8 = "(and " + " ".join(f"(= p_{s} 0)" for s in list(range(8)) + list(range(56, 64))) + ")"

    run_z3(
        [
            f"(assert {no_w_officer})",
            f"(assert {no_r1_r8})",
            "(assert (and end_schada_org (not end_ck_strict)))",
            "(assert (not end_ck_naive))",
            "(assert w_pawn_can_move)",
            f"(assert (<= {total_pieces} 4))",
        ],
        "CHECK 2: Inter-Spec Divergence (schada.org ENDS vs C&K CONTINUES)",
    )

    run_z3(
        [
            f"(assert {no_w_officer})",
            "(assert (and end_ck_naive (not end_ck_strict)))",
            "(assert w_pawn_can_move)",
            f"(assert (<= {total_pieces} 4))",
        ],
        "CHECK 3: Intra-Spec Split — Joint Blockage (Reading A 'remove-enemy' ENDS vs Reading B CONTINUES)",
    )


def verify_opening_reachability() -> None:
    print("\n=== CHECK 4: Reachability from Official 32-Piece Starting Setup ===")
    board: dict[int, tuple[str, str, bool]] = {}
    for x, f_char in enumerate(FILES):
        board[sq_to_idx(f"{f_char}1")] = ("W", "FO" if x % 2 == 0 else "O", False)
        board[sq_to_idx(f"{f_char}2")] = ("W", "P", False)
        board[sq_to_idx(f"{f_char}8")] = ("B", "FO" if x % 2 == 1 else "O", False)
        board[sq_to_idx(f"{f_char}7")] = ("B", "P", False)

    def is_legal(side: str, src: int, dst: int) -> bool:
        if src not in board or board[src][0] != side:
            return False
        _, kind, left_base = board[src]
        base_r = 0 if side == "W" else 7
        goal_r = 7 if side == "W" else 0
        enemy_goal_r = 0 if side == "W" else 7
        sy, dy = src // 8, dst // 8
        if kind in ("FO", "O"):
            if sy == goal_r and dy != goal_r:
                return False
            if left_base and dy == base_r:
                return False
        for inter, adst in PATHS[src]:
            if adst != dst:
                continue
            if any(m in board and not (kind == "FO" and board[m][0] == side) for m in inter):
                continue
            if dst in board:
                if board[dst][0] == side:
                    continue
                if dy == enemy_goal_r and board[dst][1] in ("FO", "O"):
                    continue
            return True
        return False

    # Note: none of these 28 half-moves starts from c6 or d6, so the sequence
    # is 100% legal on BOTH the corrected symmetric board and the C&K PDF board.
    white_moves = [
        ("a2", "c4"), ("c4", "d3"), ("d3", "b3"), ("b3", "a3"), ("a3", "c3"),
        ("c2", "a4"), ("a4", "b3"), ("b3", "a3"),
        ("g2", "e4"), ("e4", "d4"), ("d4", "f4"), ("f4", "e3"),
        ("e2", "g4"), ("g4", "g3"),
    ]
    black_moves = [
        ("h8", "h6"), ("f8", "f6"), ("b8", "b6"), ("h7", "f5"), ("f7", "f8"),
        ("d7", "e6"), ("c7", "e5"), ("c8", "c7"), ("a7", "b8"), ("a8", "a7"),
        ("a7", "a5"), ("b7", "a7"), ("b6", "a6"), ("b8", "b6"),
    ]

    seen: dict[tuple, int] = {}
    for turn, ((wu, wv), (bu, bv)) in enumerate(zip(white_moves, black_moves), 1):
        for side, u, v in [("W", wu, wv), ("B", bu, bv)]:
            s_idx, d_idx = sq_to_idx(u), sq_to_idx(v)
            assert is_legal(side, s_idx, d_idx), f"Illegal move at turn {turn}: {side} {u}->{v}"
            base_r = 0 if side == "W" else 7
            p = board.pop(s_idx)
            board[d_idx] = (p[0], p[1], p[2] or (p[1] in ("FO", "O") and (d_idx // 8) != base_r))
            next_turn = "B" if side == "W" else "W"
            key = (next_turn, tuple(sorted((k, val) for k, val in board.items())))
            seen[key] = seen.get(key, 0) + 1
            assert seen[key] < 3, "Threefold repetition triggered"
        print(f"    {turn:2d}. {wu}-{wv:3s}  {bu}-{bv}")

    w_high_moves = [
        (idx_to_sq(s), idx_to_sq(dst))
        for s, (side, kind, _) in board.items()
        if side == "W" and kind in ("FO", "O") and (s // 8) != 7
        for _, dst in PATHS[s]
        if is_legal("W", s, dst)
    ]
    w_pawn_moves = [
        (idx_to_sq(s), idx_to_sq(dst))
        for s, (side, kind, _) in board.items()
        if side == "W" and kind == "P"
        for _, dst in PATHS[s]
        if is_legal("W", s, dst)
    ]
    # Compute exact goal + tiebreak scores (2/7 per rank advanced for FO, 1/7 for O)
    def score_tuple(side: str) -> tuple[int, int, int]:
        goal_r = 7 if side == "W" else 0
        goal_pts, mat_out, adv_sevenths = 0, 0, 0
        for s, (p_side, kind, _) in board.items():
            if p_side != side or kind not in ("FO", "O"):
                continue
            w = 2 if kind == "FO" else 1
            r = s // 8
            if r == goal_r:
                goal_pts += w
            else:
                mat_out += w
                ranks_adv = r if side == "W" else (7 - r)
                adv_sevenths += w * ranks_adv
        return (goal_pts, mat_out, adv_sevenths)

    w_score = score_tuple("W")
    b_score = score_tuple("B")
    assert len(board) == 32 and len(w_high_moves) == 0 and len(w_pawn_moves) == 7
    assert b_score > w_score and w_score == (0, 12, 0) and b_score == (0, 12, 16)
    print("  Verified at Turn 15 (White to move): 32/32 pieces alive, 0 captures, Black never crossed rank 5.")
    print(f"  -> White high-piece legal moves: {len(w_high_moves)}/8 | White pawn legal moves: {len(w_pawn_moves)} ({w_pawn_moves})")
    print(f"  -> Tiebreak score (goal_pts, material_out, advancement_7ths): Black {b_score} > White {w_score} (16/7 vs 0)")
    print("  -> schada.org spec: GAME OVER IMMEDIATELY (Black wins 16/7 to 0 on advancement tiebreak)")
    print("  -> C&K spec:        GAME CONTINUES (friendly self-block does not end the game)")


if __name__ == "__main__":
    check_board_symmetry()
    check_smt_divergences()
    verify_opening_reachability()
