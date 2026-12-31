# spec-diff-gates

**Lightweight SMT specification diffing with Python + Z3 before AI coding agents write code and tests.**

![Z3 Spec Witnesses](docs/z3_witnesses.svg)

## Why this exists

When coding agents author both the implementation and the test suite in an agentic software factory, a **100% green CI pipeline** no longer proves specification fidelity — it often proves only internal consistency. Faced with an ambiguous or self-contradictory prose requirement, an agent does not pause to ask a product question; it picks one interpretation silently and writes unit tests that ratify its own choice.

Large enterprise repositories bury this failure mode under years of accidental complexity, while toy CRUD benchmarks lack real state invariants. This repository uses a complete, small-scale stateful rules engine — **Schada** (Jan Boogerd, 1936–1939), an 8×8 abstract strategy game where the square a piece stands on dictates how it moves — to demonstrate how lightweight finite-domain SMT queries (`QF_FD` in Z3, `< 1.3 s` total runtime) surface hidden specification defects *before* code generation:

1. **Global invariant vs. reference artifact (`10 ms`)** — The prose reconstruction states that the top half of the board is a 180° rotation of the bottom half. Checking `data/board.json` against the published C&K PDF diagram exposes a 4-square symmetry defect (`c6` and `d6` swapped, `60/64`).
2. **Inter-specification SMT diffing (`~450 ms` in Z3)** — Two published interpretations of the rules phrase the blockade termination condition differently:
   - `schada.org`: the game ends when a player has *no legal move* for any high piece outside the goal line.
   - `C&K` (*Abstract Games*, Kerry Handscomb's interpretation of the vague 1939 booklet): blocking pieces must be *enemy* pieces; friendly pieces blocking a high piece do not end the game.
   - Z3 extracts a **readable 4-piece witness** (`wFO@h6, wP@e3, wP@f6, bO@f7`, Panel 1 above) showing that even a *Field Officer* (which can jump friendly pieces) can be self-blocked solely by friendly landing squares while friendly pawns remain free to clear the path on the next turn.
3. **Intra-specification formalization split (`~750 ms` in Z3)** — Even after choosing C&K's prose rule, two natural formalizations disagree under **joint friendly + enemy blockage**. Z3 extracts a **4-piece witness** (`wFO@h4, wP@h3, bP@f4, bFO@h5`, Panel 2 above) where Reading A (*"removing enemy pieces unblocks a move"*, opening `h4 → f5`) ends the game, whereas Reading B (*"still immobile when friendly pieces are ignored"*, `¬M(∅, E)`) continues because White's own movable pawn on `h3` is the only piece blocking `h4 → h3`.
4. **Reachability from the official 32-piece starting setup** — Verifies an explicit **14-turn (28-ply) legal opening** (no move originates from `c6` or `d6`, so the same opening is legal on both published board layouts) with zero captures, zero threefold repetitions, and no Black piece ever crossing rank 5, reaching a state where all 8 White high pieces have 0 legal moves while 7 White pawn moves remain legal. Under one published interpretation, the game terminates immediately at Turn 15 and Black wins (`16/7` to `0`) on the advancement tiebreak; under the other, play continues normally.

## Quick start

Requires Python 3.10+ (standard library only) and the `z3` CLI binary (`brew install z3` on macOS, `apt install z3` on Debian/Ubuntu):

```sh
python3 verify_specs.py
```

Regenerate the witness diagram SVG (`docs/z3_witnesses.svg`):

```sh
python3 render_witnesses_svg.py
```

## Repository layout

- `verify_specs.py` — Self-contained symmetry checker, SMT-LIB2 (`QF_FD`) generator for Z3, and 28-ply legal opening reachability verifier.
- `render_witnesses_svg.py` — Pure-Python SVG renderer for the two 4-piece Z3 counterexample witnesses.
- `data/board.json` — The 64 square movement patterns of Schada (from [`diy_schada`](https://github.com/rbellec/diy_schada)).
- `docs/z3_witnesses.svg` — Side-by-side visual diagram of the inter-spec and intra-spec Z3 witnesses.

## License

MIT — Raphaël Bellec (Invariant Lab).
