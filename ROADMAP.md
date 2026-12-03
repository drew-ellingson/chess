# drewbert roadmap

A phased plan, with explicit test gates between phases. Each gate is a concrete check — not a vibe — because chess engine bugs hide in long tails of move sequences.

## Phase 1 — Foundations

Build the data structures and rules of chess.

- `Position` (mailbox, make/unmake)
- `Move`
- FEN parse/serialize
- ASCII board print
- Legal move generation

**Test gate: perft.** Move generation is correct iff `perft` node counts match published reference values across the standard test suite (starting position, Kiwipete, positions 3-6) at depths 1-3 (default) and 4+ (slow). See `tests/core/test_perft.py`. Bugs in special moves (castling, en passant, promotion) and pin/check handling will be exposed by perft and almost nothing else.

## Phase 2 — Naive engine

Make it play chess, even if poorly.

- Material-only evaluation
- Fixed-depth minimax
- CLI to play against the engine

**Test gate:** plays a full game with zero illegal moves. Finds mate-in-1 at depth 2. Finds mate-in-2 at depth 4. Add a small "find the best move" puzzle suite.

## Phase 3 — Real engine + measurement

Make it play chess well, and make every improvement measurable.

The first two items establish the measurement infrastructure that lets every subsequent change be tested in self-play and (eventually) against rated opponents. UCI is built against the current constant-depth engine — no search improvements required first; the protocol doesn't care what your search does, only that it produces a `bestmove`. From there each engine improvement ships with a self-play Elo delta in its PR body.

- [x] UCI adapter (constant-depth search; time control ignored initially)
- [x] Tournament harness (cute-chess) with self-play A/B, Stockfish skill ladder, and gauntlets
- [x] Alpha-beta pruning
- [x] Iterative deepening with time management
- [x] Move ordering: PV move along the previous principal variation
- [x] Move ordering: MVV-LVA
- [x] Quiescence search
- [x] Piece-square tables
- [x] Zobrist hashing
- [x] Repetition and insufficient-material draw detection
- [ ] 50-move rule
- [ ] Basic positional evaluation: mobility, pawn structure, king safety (optional: NNUE replaces the handcrafted eval in phase 4)

The build order diverged from the original list: ordering and quiescence went ahead of Zobrist/TT because they were smaller and expected to pay more per hour.

**Test gates:** every PR after the harness lands carries a self-play Elo delta vs. prior tip. End-of-phase: in self-tournament against the phase-2 engine, wins ≥80%. First scoring result against Stockfish skill 0 expected after alpha-beta + iterative deepening (likely with TT) — that becomes the engine's first anchored absolute Elo.

**Progress:** the first anchored result came without a TT: 57.5% vs. Stockfish Skill 0 at 120+1 (`8cd638a`, PV + MVV-LVA). With quiescence and PSTs (`e3f65cc`), a 120+1 gauntlet scored 80% vs. Skill 0, 75% vs. Skill 1, and 30–45% vs. Skills 2–4. That puts it roughly at 1600 CCRL Blitz, and the number is noisy. Zobrist hashing and draw detection passed the SPRT merge gate (`make harness-sprt-vs-main`) against `main`.

From here on, the merge gate for a strength PR is the SPRT against `main`, not a fixed-length match.

## The plan from here: concepts in Python, then the port to Rust

Search depth in Python sits below 5 at blitz time controls, and the NNUE plan needs far more search throughput than Python can deliver for self-play data. That makes a port to Rust necessary, not optional. The order is chosen so that a new engine concept and a new language are never learned at the same time:

1. **Phase 4:** learn every remaining engine concept in Python, where the tools and tests are familiar.
2. **Phase 5:** port to Rust, rebuilding only things already understood. The Python engine is frozen and becomes the reference the Rust engine is checked against.
3. **Phase 6:** climb strength in Rust: NNUE at scale and search refinements.

Measured on 2026-11-30, as context for what Python can and can't do: drewbert perft runs at about 75k nodes/s, while python-chess's pure-Python bitboards manage about 560k nodes/s. So bitboards have roughly 7–8× headroom on movegen in Python, worth about 3.5–4× on search speed, or about one ply. A compiled bitboard engine is expected to be two orders of magnitude faster than today's engine.

## Phase 4 — Remaining concepts, in Python

Each item is something new to learn. Speed matters only as far as it makes testing practical.

- [ ] Transposition table: best-move hints first, then stored scores with bounds (see explainer 05)
- [ ] Move ordering: killer moves, history heuristic
- [ ] Bitboard board representation and move generation, with legality from check and pin masks instead of make-and-test
- [ ] Minimal NNUE pipeline: self-play data generation → PyTorch training → exported quantised weights → inference with incremental accumulator updates

**Test gates:**
- TT and move ordering: SPRT pass against `main`. Search results unchanged where they should be: same best move and score at a fixed depth with the TT off.
- Bitboards: the full perft suite, plus nodes/s in `benchmarks/perft` and `benchmarks/search` against the mailbox baseline.
- NNUE: judged on the pipeline, not on Elo at a real time control, because Python is too slow at both inference and data generation for the net to show its strength there.
  - Incremental accumulator output equals a from-scratch forward pass on every position.
  - A reference forward pass, in Python with the same quantised integer arithmetic, matches inference exactly.
  - At a **fixed depth**, which removes the speed penalty, the NNUE beats material-only eval and approaches the handcrafted eval.

## Phase 5 — Port to Rust

Rebuild what is already understood, to learn Rust. No new engine concepts in this phase.

- [ ] Tag the Python engine as the frozen reference before starting
- [ ] Bitboard position and move generation
- [ ] Search with TT, move ordering and quiescence; the handcrafted eval
- [ ] UCI adapter; the harness learns to build Rust engines in worktrees
- [ ] NNUE inference loading the weights format from phase 4; self-play data generation moves to Rust

**Test gates:**
- Perft matches the published counts.
- **Root-score parity:** at a fixed depth with the TT off and the same eval, Rust and the Python reference return the same root score on a position suite. Alpha-beta's root value doesn't depend on move order, though node counts will differ. Check that this holds for quiescence and draw rules before relying on it.
- NNUE inference matches the Python reference forward pass exactly.
- SPRT against the frozen Python reference.

## Phase 6 — Strength climbing, in Rust

Optional, and the levers compose.

- **NNUE at scale:** larger data sets, bigger nets, repeated rounds of self-play bootstrapping. Self-play data only, no external games or labels.
- **Classical refinements:** null-move pruning, late move reductions, futility pruning, aspiration windows.
- **Speed:** profile-driven work on accumulator updates, memory layout and vectorised loops.

## Phase 7 — Web app

- FastAPI backend
- Websocket for live play
- JS frontend with a board widget (chessboardjs or react-chessboard)
- The backend drives the Rust engine over UCI, or through PyO3 bindings

**Test gate:** full game playable in the browser.

## Phase 8 — Offshoots

- Lichess game analysis (pull PGN via API, run through engine, surface mistake patterns)
- Variants (new pieces, possibly drafting)
- Cheat detection (Ken Regan-style statistical analysis over engine top-N agreement)

## Deferred — movegen optimizations

Captured here so they don't get lost; not gating any phase. The bitboard
rewrite in phase 4 replaces the mailbox movegen these apply to, so most of them
are moot unless the mailbox code is kept around for longer. The profile from
`make profile` on 2026-11-30 confirmed the first and last as real costs.

- **Remove `Coord` NamedTuple from movegen.** Operate on integer square
  indices throughout. Eliminates per-square allocation and the positional /
  named-field ambiguity that bit early code.
- **Dedicated `first_piece_along_ray` attack primitive.** `is_square_attacked`
  currently shares the ray walker with movegen. That walker returns the full
  list of squares — fine for movegen, more work than attack detection needs.
  Attack detection only needs "is there an attacker of color X anywhere along
  this ray?" with short-circuit on the first hit.
- **King-square caching.** Cache `king_square(color)` per position instead of
  scanning all 64 squares each call. Invalidate / update inside `make_move` /
  `unmake_move`. Tricky: king moves *and* king captures both invalidate.
- **`CastlingRights` immutable → mutable.** Currently frozen + `dataclasses.replace`
  in make/unmake to dodge snapshot aliasing. A mutable variant with explicit
  copy semantics in the Undo struct would avoid the per-move dataclass
  allocation. Watch for the aliasing bugs the freezing was protecting against.
