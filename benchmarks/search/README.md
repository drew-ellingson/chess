# search benchmark

Times and profiles a real search: `best_move` at a fixed depth over a small suite of positions (opening,
middlegame, Kiwipete, rook endgame). Unlike perft, this includes the eval, move ordering, quiescence and
draw detection, so it shows where the engine's time actually goes when it thinks.

For the record schema and the cross-benchmark reader, see [`benchmarks/README.md`](../README.md).

## Run

```sh
make profile                                                  # same as the first line below
uv run python benchmarks/search/run.py                        # depth 3, 3 timed passes, then a profile
uv run python benchmarks/search/run.py --runs 1 --no-record   # just the profile, don't record history
uv run python benchmarks/search/run.py --eval materialistic   # profile with a different eval
uv run snakeviz benchmarks/search/d3.prof                     # interactive view of the last profile
```

A default run takes about a minute. Most of that is the profiled pass, which is slower than the timed
passes because cProfile adds a cost to every function call.

## Headline metric

`nodes_per_sec` over the whole suite, counting regular and quiescence nodes, from the best (minimum) time.
The search is at a fixed depth, so every run on a commit searches exactly the same tree; the runner checks
that and refuses to record a run where the node counts change. Between commits, node counts change whenever
search or move ordering changes, so compare nodes/sec (cost per node) and node counts (tree size)
separately.

## Reading the profile

The runner prints two tables:

- **By own time (`tottime`)**: time spent inside each function's own code, excluding the functions it calls.
  This is where the work is done. Optimise from the top of this table.
- **By cumulative time (`cumtime`)**: time inside a function including everything it calls. This tells you
  which part of the engine the work happens under (search, quiescence, legality checks, eval).

`ncalls` shows `total/primitive` for recursive functions: `7499/12` means 7,499 calls in total, of which 12
were entered from outside the recursion.

cProfile charges a fixed overhead per call, so tiny functions called millions of times look more expensive
than they really are. The ranking is still useful; the absolute numbers are inflated.
