"""`Position.remaining_material`: a count of the pieces on the board, kept up to date by make/unmake.

The contract these tests pin down:

- It counts every piece on the board, kings included, keyed by `Piece` (colour and type).
- It counts pieces only. Empty squares are not material, so there is no `None` entry.
- After any make_move it equals the count recomputed from the board. Captures (en passant included) remove a
  piece; promotions remove a pawn and add the promoted piece; a capture-promotion does both.

The central check is the same as for the Zobrist hash: incremental == from scratch after every move. The
make/unmake round trip in test_position.py covers restoring it, because `diff_positions` compares this field.

Comparisons use Counter equality, which since Python 3.10 treats a zero count and a missing key as equal. So a
piece type that has been captured down to zero may stay in the Counter with count 0; these tests don't care.
"""

import random
from collections import Counter

import pytest

from drewbert.adapters.fen import alg_sq_to_int, parse_fen
from drewbert.core.move import Move
from drewbert.core.movegen import generate_legal_moves, generate_pseudo_legal_moves
from drewbert.core.position import Position
from drewbert.core.types import Color, Piece, PieceType
from tests.core.test_position import FENS
from tests.core.test_zobrist import SPECIAL_MOVE_FENS

START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

PROMOTION_LETTERS = {"q": PieceType.QUEEN, "r": PieceType.ROOK, "b": PieceType.BISHOP, "n": PieceType.KNIGHT}

W = Color.WHITE
B = Color.BLACK


def scratch_material(position: Position) -> Counter[Piece]:
    """The material count recomputed from the board: every piece, no empty squares."""
    return Counter(p for p in position.squares if p is not None)


def play(fen: str, *uci_moves: str) -> Position:
    """Parse FEN and apply moves given as "e2e4" or "b7b8q"-style strings."""
    position = parse_fen(fen)
    for uci in uci_moves:
        promotion = PROMOTION_LETTERS[uci[4]] if len(uci) == 5 else None
        position.make_move(Move(alg_sq_to_int(uci[:2]), alg_sq_to_int(uci[2:4]), promotion))
    return position


def count(position: Position, piece_type: PieceType, color: Color) -> int:
    return position.remaining_material[Piece(piece_type, color)]


# ---- from FEN ----


def test_start_position_counts() -> None:
    position = parse_fen(START_FEN)

    expected = {
        PieceType.PAWN: 8,
        PieceType.KNIGHT: 2,
        PieceType.BISHOP: 2,
        PieceType.ROOK: 2,
        PieceType.QUEEN: 1,
        PieceType.KING: 1,
    }
    for color in (W, B):
        for piece_type, n in expected.items():
            assert count(position, piece_type, color) == n, f"{color} {piece_type}"


def test_empty_squares_are_not_counted() -> None:
    """Building the Counter straight from `squares` would also count the 32 empty squares under `None`."""
    position = parse_fen(START_FEN)

    assert None not in position.remaining_material
    assert sum(position.remaining_material.values()) == 32


@pytest.mark.parametrize("fen", [*FENS, *SPECIAL_MOVE_FENS])
def test_parsed_position_matches_scratch(fen: str) -> None:
    assert parse_fen(fen).remaining_material == scratch_material(parse_fen(fen))


# ---- each kind of move ----


def test_quiet_move_changes_nothing() -> None:
    before = parse_fen(START_FEN).remaining_material.copy()

    assert play(START_FEN, "g1f3").remaining_material == before


def test_capture_removes_the_captured_piece() -> None:
    """1.e4 d5 2.exd5: Black loses a pawn, White keeps all eight."""
    position = play(START_FEN, "e2e4", "d7d5", "e4d5")

    assert count(position, PieceType.PAWN, B) == 7
    assert count(position, PieceType.PAWN, W) == 8


def test_en_passant_removes_the_pawn_beside_the_target_square() -> None:
    """The captured pawn isn't on the destination square, so a count keyed off `to_square` would miss it."""
    position = play("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "e5d6")

    assert count(position, PieceType.PAWN, B) == 0
    assert count(position, PieceType.PAWN, W) == 1
    assert position.remaining_material == scratch_material(position)


@pytest.mark.parametrize("letter", ["q", "r", "b", "n"])
def test_promotion_swaps_a_pawn_for_the_promoted_piece(letter: str) -> None:
    position = play("4k3/1P6/8/8/8/8/8/4K3 w - - 0 1", f"b7b8{letter}")

    assert count(position, PieceType.PAWN, W) == 0
    assert count(position, PROMOTION_LETTERS[letter], W) == 1
    assert position.remaining_material == scratch_material(position)


def test_capture_promotion_removes_both_pawn_and_captured_piece() -> None:
    """b7xa8=Q: White's pawn becomes a queen and Black's rook is gone."""
    position = play("r3k3/1P6/8/8/8/8/8/4K3 w - - 0 1", "b7a8q")

    assert count(position, PieceType.PAWN, W) == 0
    assert count(position, PieceType.QUEEN, W) == 1
    assert count(position, PieceType.ROOK, B) == 0
    assert position.remaining_material == scratch_material(position)


def test_castling_changes_nothing() -> None:
    fen = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1"
    before = parse_fen(fen).remaining_material.copy()

    assert play(fen, "e1g1").remaining_material == before


# ---- incremental == from scratch ----


@pytest.mark.parametrize("fen", [*FENS, *SPECIAL_MOVE_FENS])
def test_incremental_matches_scratch_after_every_pseudo_legal_move(fen: str) -> None:
    position = parse_fen(fen)
    for move in generate_pseudo_legal_moves(position):
        undo = position.make_move(move)
        assert position.remaining_material == scratch_material(position), f"{fen} after {move}"
        position.unmake_move(undo)


@pytest.mark.parametrize("fen", [*FENS, *SPECIAL_MOVE_FENS])
def test_incremental_matches_scratch_two_plies_deep(fen: str) -> None:
    """Second-ply moves include recaptures and captures of a piece that just promoted."""
    position = parse_fen(fen)
    for first in generate_legal_moves(position):
        first_undo = position.make_move(first)
        for second in generate_legal_moves(position):
            undo = position.make_move(second)
            assert position.remaining_material == scratch_material(position), f"{fen} after {first} {second}"
            position.unmake_move(undo)
        position.unmake_move(first_undo)


@pytest.mark.parametrize("seed", range(20))
def test_incremental_matches_scratch_over_random_games(seed: int) -> None:
    """Long random games trade most of the material off, so counts reach zero and stay there."""
    rng = random.Random(seed)
    position = parse_fen(START_FEN)
    played: list[Move] = []

    for _ in range(200):
        moves = generate_legal_moves(position)
        if not moves:
            break
        move = rng.choice(moves)
        position.make_move(move)
        played.append(move)
        assert position.remaining_material == scratch_material(position), (
            f"seed {seed} after {' '.join(map(repr, played))}"
        )


# ---- unmake ----


@pytest.mark.parametrize(
    ("fen", "uci"),
    [
        pytest.param("r3k3/1P6/8/8/8/8/8/4K3 w - - 0 1", "b7a8q", id="capture-promotion"),
        pytest.param("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "e5d6", id="en-passant"),
        pytest.param("4k3/1P6/8/8/8/8/8/4K3 w - - 0 1", "b7b8n", id="underpromotion"),
    ],
)
def test_unmake_restores_material(fen: str, uci: str) -> None:
    position = parse_fen(fen)
    before = position.remaining_material.copy()
    promotion = PROMOTION_LETTERS[uci[4]] if len(uci) == 5 else None

    undo = position.make_move(Move(alg_sq_to_int(uci[:2]), alg_sq_to_int(uci[2:4]), promotion))
    position.unmake_move(undo)

    assert position.remaining_material == before


def test_separate_positions_do_not_share_a_counter() -> None:
    """A capture on one position must not change the count on another parsed from the same FEN."""
    fen = "rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 2"
    a = parse_fen(fen)
    b = parse_fen(fen)
    a.make_move(Move(alg_sq_to_int("e4"), alg_sq_to_int("d5")))

    assert count(b, PieceType.PAWN, B) == 8
