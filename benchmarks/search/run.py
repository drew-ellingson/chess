"""Search benchmark and profiler: where does drewbert spend its time when it actually thinks?

perft (benchmarks/perft/) times movegen and make/unmake only. A real search also spends time in the eval,
move ordering, quiescence and draw detection, so this runs `best_move` at a fixed depth over a small suite
of positions and reports two things:

1. Throughput: nodes/sec (regular + quiescence nodes) over the whole suite, from the best of `--runs` timed
   runs. Appended to `results.jsonl` in the shared schema, so `benchmarks/analyze.py` tracks it over time.
2. Profile: one extra pass over the suite under cProfile. The aggregated stats go to `<label>.prof` next to
   `results.jsonl` (gitignored), and the top functions are printed by own time and by cumulative time.

A fixed depth, not a time limit, keeps the work identical between runs and between commits: same positions,
same depth, same tree. That's what makes nodes/sec comparable. The runs also check that each position
searches the same number of nodes every time, since search at a fixed depth is deterministic.

Run:
    uv run python benchmarks/search/run.py                     # suite at depth 3, 3 timed runs + profile
    uv run python benchmarks/search/run.py --runs 1 --no-record  # quick look at the profile only
    uv run python benchmarks/search/run.py --depth 4 --label d4  # deeper; much slower
    uv run snakeviz benchmarks/search/d3.prof                  # interactive view of the last profile
"""

import argparse
import cProfile
import json
import platform
import pstats
import subprocess
import sys
import time
from pathlib import Path

from drewbert.adapters.fen import parse_fen
from drewbert.adapters.uci import EVALS
from drewbert.search.negamax import best_move
from drewbert.search.types import SearchContext

# A spread of game phases, so the profile isn't dominated by one kind of position.
SUITE: dict[str, str] = {
    "start": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    "italian": "r1bqk1nr/pppp1ppp/2n5/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4",
    "kiwipete": "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "rook-endgame": "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
}
DEFAULT_DEPTH = 3
DEFAULT_RUNS = 3
DEFAULT_EVAL = "comprehensive"
# How many functions to print in each of the two terminal tables.
TOP_N = 20

BENCHMARK_NAME = "search"
RESULTS_DIR = Path(__file__).parent
RESULTS_FILE = RESULTS_DIR / "results.jsonl"


def _git_sha() -> str:
    """Return the short git SHA, or 'unknown' if not in a repo / git missing."""
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown"


def _median(values: list[float]) -> float:
    """Median of a list. For even N, returns the average of the two middle values."""
    s = sorted(values)
    mid = len(s) // 2
    return s[mid] if len(s) % 2 else (s[mid - 1] + s[mid]) / 2


def search_suite(depth: int, eval_name: str) -> dict[str, int]:
    """Search every suite position to `depth` once. Returns total nodes (regular + quiescence) per position."""
    evaluator = EVALS[eval_name]
    nodes: dict[str, int] = {}
    for name, fen in SUITE.items():
        result = best_move(parse_fen(fen), evaluator, SearchContext(depth_limit=depth))
        nodes[name] = result.nodes_computed
    return nodes


def benchmark(depth: int, runs: int, eval_name: str, label: str) -> dict:
    """Time `runs` passes over the suite and return a record dict following the shared schema.

    Raises RuntimeError if a position searches a different number of nodes on different runs: fixed-depth
    search should be deterministic, and if it isn't, the timings aren't measuring the same work.
    """
    times: list[float] = []
    expected: dict[str, int] | None = None
    for i in range(runs):
        start = time.perf_counter()
        nodes = search_suite(depth, eval_name)
        elapsed = time.perf_counter() - start
        if expected is None:
            expected = nodes
        elif nodes != expected:
            raise RuntimeError(f"non-deterministic search: run {i + 1} gave {nodes}, run 1 gave {expected}")
        times.append(elapsed)
        print(f"  run {i + 1}/{runs}: {elapsed:.2f}s  ({sum(nodes.values()):,} nodes)")

    assert expected is not None
    total_nodes = sum(expected.values())
    best = min(times)
    return {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "commit": _git_sha(),
        "benchmark": BENCHMARK_NAME,
        "label": label,
        "runs": runs,
        "best_seconds": round(best, 6),
        "median_seconds": round(_median(times), 6),
        "metric": {"name": "nodes_per_sec", "value": int(total_nodes / best) if best > 0 else 0, "unit": "nodes/sec"},
        "environment": {
            "python_version": sys.version.split()[0],
            "platform": platform.platform(),
            "machine": platform.machine(),
        },
        "params": {"depth": depth, "eval": eval_name, "nodes": total_nodes, "nodes_by_position": expected},
    }


def run_profile(depth: int, eval_name: str, label: str) -> Path:
    """Search the suite once under cProfile, save `<label>.prof`, and print the top functions two ways."""
    prof_path = RESULTS_DIR / f"{label}.prof"
    print(f"\nprofiling one pass at depth {depth} (cProfile slows the run, most in small, hot functions) ...")
    profiler = cProfile.Profile()
    profiler.enable()
    search_suite(depth, eval_name)
    profiler.disable()
    profiler.dump_stats(prof_path)

    stats = pstats.Stats(profiler).strip_dirs()
    print(f"\n==== top {TOP_N} by own time (tottime): where the work is actually done ====")
    stats.sort_stats(pstats.SortKey.TIME).print_stats(TOP_N)
    print(f"\n==== top {TOP_N} by cumulative time (cumtime): which calls the work happens under ====")
    stats.sort_stats(pstats.SortKey.CUMULATIVE).print_stats(TOP_N)
    print(f"saved {prof_path}")
    print(f"view with: uv run snakeviz {prof_path}")
    return prof_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--depth", type=int, default=DEFAULT_DEPTH, help=f"search depth (default: {DEFAULT_DEPTH})")
    parser.add_argument("--runs", type=int, default=DEFAULT_RUNS, help=f"timed passes (default: {DEFAULT_RUNS})")
    parser.add_argument("--eval", default=DEFAULT_EVAL, choices=sorted(EVALS), help=f"default: {DEFAULT_EVAL}")
    parser.add_argument("--label", default=None, help="grouping label for analyze.py (default: 'd{depth}')")
    parser.add_argument("--no-profile", action="store_true", help="skip the cProfile pass")
    parser.add_argument("--no-record", action="store_true", help="don't append to results.jsonl")
    args = parser.parse_args()

    label = args.label or f"d{args.depth}"
    print(f"search suite ({', '.join(SUITE)}) at depth {args.depth}, eval {args.eval}")
    record = benchmark(args.depth, args.runs, args.eval, label)

    metric = record["metric"]
    print(f"\nbest {record['best_seconds']:.2f}s, median {record['median_seconds']:.2f}s")
    print(f"{metric['name']}: {metric['value']:,} {metric['unit']} (best time)")
    for name, nodes in record["params"]["nodes_by_position"].items():
        print(f"  {name:>14}: {nodes:,} nodes")

    if args.no_record:
        print("(--no-record passed; not appending to results.jsonl)")
    else:
        with RESULTS_FILE.open("a") as f:
            f.write(json.dumps(record) + "\n")
        print(f"appended to {RESULTS_FILE}")

    if not args.no_profile:
        run_profile(args.depth, args.eval, label)
    return 0


if __name__ == "__main__":
    sys.exit(main())
