"""Draw rules as facts about a position: repetition (from the Zobrist history) and insufficient material.

These tests assume two functions in a new module, `drewbert.core.draws`:

    is_repetition(position) -> bool
        True if the current position already occurred earlier in `zobrist_hash_history`, with the same side
        to move. Twofold, not threefold: inside a search the first repeat is scored as a draw (doc 05).
    is_insufficient_material(position) -> bool
        True for K v K, and K plus a single knight or bishop v K, either colour.

The names and module are a proposal. If you put them somewhere else, only the import below changes.
"""

import pytest

from drewbert.adapters.fen import alg_sq_to_int, parse_fen
from drewbert.core.draws import is_insufficient_material, is_repetition
from drewbert.core.move import Move
from drewbert.core.position import Position

START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
KNIGHTS_OUT_AND_BACK = ["g1f3", "g8f6", "f3g1", "f6g8"]


def play(fen: str, *uci_moves: str) -> Position:
    position = parse_fen(fen)
    for uci in uci_moves:
        position.make_move(Move(alg_sq_to_int(uci[:2]), alg_sq_to_int(uci[2:4])))
    return position


# ---- repetition ----


def test_fresh_position_is_not_a_repetition() -> None:
    assert not is_repetition(parse_fen(START_FEN))


def test_position_seen_once_before_is_a_repetition() -> None:
    """After Nf3 Nf6 Ng1 Ng8 the start position is back, White to move: the second occurrence counts."""
    assert is_repetition(play(START_FEN, *KNIGHTS_OUT_AND_BACK))


def test_third_occurrence_is_a_repetition() -> None:
    assert is_repetition(play(START_FEN, *KNIGHTS_OUT_AND_BACK, *KNIGHTS_OUT_AND_BACK))


@pytest.mark.parametrize("plies", [1, 2, 3])
def test_partway_through_the_shuffle_is_not_a_repetition(plies: int) -> None:
    """Each intermediate position is new. Catches a scan that compares the current hash with itself, or
    checks every entry instead of every second one."""
    assert not is_repetition(play(START_FEN, *KNIGHTS_OUT_AND_BACK[:plies]))


def test_unmaking_the_repeating_move_clears_the_repetition() -> None:
    position = play(START_FEN, *KNIGHTS_OUT_AND_BACK[:3])
    undo = position.make_move(Move(alg_sq_to_int("f6"), alg_sq_to_int("g8")))
    assert is_repetition(position)

    position.unmake_move(undo)
    assert not is_repetition(position)


def test_new_position_after_a_repetition_is_not_a_repetition() -> None:
    """The game repeated, then a pawn moved. The position after the pawn move is new."""
    assert not is_repetition(play(START_FEN, *KNIGHTS_OUT_AND_BACK, "e2e4"))


# Twofold repetitions reached with each parity of halfmove clock. Only every second history entry has the same
# side to move, and a scan that steps by two from the wrong end lands on the other side's positions whenever the
# clock is odd. Each line starts with pawn moves so the clock is zero, then shuffles back into an earlier position.
REPETITIONS_BY_CLOCK = [
    # 1.e3 e6, then knights out and back: the position after 1...e6 recurs. Clock 4. Single pawn pushes, because
    # after 1...e5 the hash includes the e6 en passant square, so the shuffled-back position wouldn't match it.
    pytest.param(["e2e3", "e7e6", "g1f3", "g8f6", "f3g1", "f6g8"], 4, id="clock-4"),
    # 2.Nc3 Nf6 3.Nb1 Ng8 4.Nc3: the position after 2.Nc3 recurs. Clock 5.
    pytest.param(["e2e4", "e7e5", "b1c3", "g8f6", "c3b1", "f6g8", "b1c3"], 5, id="clock-5"),
    # 2.Nc3 Nc6 3.Nf3 Nf6 4.Ng1 Ng8: the position after 2...Nc6 recurs. Clock 6.
    pytest.param(["e2e4", "e7e5", "b1c3", "b8c6", "g1f3", "g8f6", "f3g1", "f6g8"], 6, id="clock-6"),
    # 2.Nc3 Nc6 3.Bc4 Nf6 4.Bf1 Ng8 5.Bc4: the position after 3.Bc4 recurs. Clock 7.
    pytest.param(["e2e4", "e7e5", "b1c3", "b8c6", "f1c4", "g8f6", "c4f1", "f6g8", "f1c4"], 7, id="clock-7"),
]


@pytest.mark.parametrize(("moves", "clock"), REPETITIONS_BY_CLOCK)
def test_repetition_is_found_with_either_halfmove_clock_parity(moves: list[str], clock: int) -> None:
    position = play(START_FEN, *moves)

    assert position.halfmove_clock == clock, "test setup: the line doesn't produce the clock it claims"
    assert is_repetition(position)


@pytest.mark.parametrize(
    "moves",
    [
        # Back to the parsed position itself, which is the first history entry.
        pytest.param(["a1a2", "e8d8", "a2a1", "d8e8"], id="back-to-parsed-position"),
        # One quiet move first, then a shuffle back to the position after it: the repeat is the second entry.
        pytest.param(["a1a2", "e8d8", "a2a1", "d8e8", "a1a2"], id="back-to-second-entry"),
    ],
)
def test_repetition_is_found_when_the_clock_reaches_past_the_start_of_the_history(moves: list[str]) -> None:
    """A FEN can carry a halfmove clock larger than the history the Position has seen. The lookback window then
    runs off the start of the history, and the scan has to land on the right side to move regardless."""
    position = play("4k3/8/8/8/8/8/8/R3K3 w - - 40 60", *moves)

    assert position.halfmove_clock > len(position.zobrist_hash_history)
    assert is_repetition(position)


def test_parsed_position_has_no_earlier_history_even_with_a_high_halfmove_clock() -> None:
    """The halfmove clock bounds how far back the scan may look. It doesn't mean the history goes back that far."""
    assert not is_repetition(parse_fen("4k3/8/8/8/8/8/8/R3K3 w - - 40 60"))


# ---- insufficient material ----


@pytest.mark.parametrize(
    "fen",
    [
        pytest.param("4k3/8/8/8/8/8/8/4K3 w - - 0 1", id="K-v-K"),
        pytest.param("4k3/8/8/8/8/8/8/4KN2 w - - 0 1", id="KN-v-K"),
        pytest.param("4k3/8/8/8/8/8/8/4KB2 w - - 0 1", id="KB-v-K"),
        pytest.param("4kn2/8/8/8/8/8/8/4K3 w - - 0 1", id="K-v-kn"),
        pytest.param("4kb2/8/8/8/8/8/8/4K3 b - - 0 1", id="K-v-kb"),
        # Bishop colour is (file + rank) % 2, not the square index's parity. Each pair below is chosen so the two
        # disagree, which a check on `square % 2` gets wrong.
        # c1 and d8 are both dark squares (indices 2 and 59).
        pytest.param("3bk3/8/8/8/8/8/8/2B1K3 w - - 0 1", id="KB-v-kb-same-colour"),
        # c1 and d2 are both dark (indices 2 and 11): two same-coloured bishops can never mate.
        pytest.param("4k3/8/8/8/8/8/3B4/2B1K3 w - - 0 1", id="KBB-same-colour-v-K"),
    ],
)
def test_insufficient_material(fen: str) -> None:
    assert is_insufficient_material(parse_fen(fen))


@pytest.mark.parametrize(
    "fen",
    [
        pytest.param(START_FEN, id="start"),
        pytest.param("4k3/8/8/8/8/8/4P3/4K3 w - - 0 1", id="KP-v-K"),
        pytest.param("4k3/8/8/8/8/8/8/R3K3 w - - 0 1", id="KR-v-K"),
        pytest.param("4k3/8/8/8/8/8/8/3QK3 w - - 0 1", id="KQ-v-K"),
        pytest.param("4kp2/8/8/8/8/8/8/4KN2 w - - 0 1", id="KN-v-KP"),
        # Two knights can't force mate, but a mate is still possible if the defender cooperates, so under the
        # rules this isn't a dead position. Don't score it as a draw.
        pytest.param("4k3/8/8/8/8/8/8/2N1KN2 w - - 0 1", id="KNN-v-K"),
        # c1 is dark and c2 is light, though both indices (2 and 10) are even. Two bishops on opposite colours
        # force mate against a lone king.
        pytest.param("4k3/8/8/8/8/8/2B5/2B1K3 w - - 0 1", id="KBB-opposite-colours-v-K"),
        # c1 is dark and c8 is light (indices 2 and 58, both even). Mate is possible with help, in a corner.
        pytest.param("2b1k3/8/8/8/8/8/8/2B1K3 w - - 0 1", id="KB-v-kb-opposite-colours"),
        pytest.param("4k3/8/8/8/8/8/8/2B1KN2 w - - 0 1", id="KBN-v-K"),
        pytest.param("4kn2/8/8/8/8/8/8/2B1K3 w - - 0 1", id="KB-v-kn"),
    ],
)
def test_sufficient_material(fen: str) -> None:
    assert not is_insufficient_material(parse_fen(fen))
