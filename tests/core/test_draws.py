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
    ],
)
def test_sufficient_material(fen: str) -> None:
    assert not is_insufficient_material(parse_fen(fen))
