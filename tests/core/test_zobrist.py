"""Zobrist hashing: the incrementally maintained hash on Position, and its history stack.

The central check is incremental == from scratch. After any make_move, `position.zobrist_hash` must equal
`gen_zobrist_hash` recomputed over the whole board. A move kind that forgets a key, or XORs one it shouldn't,
shows up there. The make/unmake round trip in test_position.py also covers the hash and history, because
`diff_positions` compares both fields.

Round trip alone isn't enough. unmake restores the hash from history rather than replaying XORs, so a wrong
incremental update still round-trips cleanly. Only the comparison against the from-scratch hash catches it.

The remaining tests pin what the hash must and must not distinguish, using FEN as the oracle. Positions that
differ only in side to move, castling rights, or en passant target must hash differently. Positions that
differ only in the halfmove and fullmove clocks must hash the same.
"""

import random
from itertools import combinations

import pytest

from drewbert.adapters.fen import alg_sq_to_int, parse_fen, to_fen
from drewbert.core.move import Move
from drewbert.core.movegen import generate_legal_moves, generate_pseudo_legal_moves
from drewbert.core.position import Position
from drewbert.core.zobrist import (
    CASTLING_RIGHTS_KEYS,
    EN_PASSANT_KEYS,
    PIECE_SQUARE_KEYS,
    WHITE_TO_MOVE_KEY,
    gen_zobrist_hash,
)
from tests.core.test_position import FENS

START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

# Positions that put each special move kind within one or two plies, beyond the shared FENS list.
SPECIAL_MOVE_FENS = [
    # Both sides can castle both ways, and the rooks face each other along open a- and h-files, so a rook can
    # also capture the opponent's home rook and strip that right.
    pytest.param("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", id="castling-white"),
    pytest.param("r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1", id="castling-black"),
    # Castling rights already partly gone: king and rook moves must not toggle rights that aren't there.
    pytest.param("r3k2r/8/8/8/8/8/8/R3K2R w Kq - 0 1", id="partial-rights-white"),
    pytest.param("r3k2r/8/8/8/8/8/8/R3K2R b Kq - 0 1", id="partial-rights-black"),
    pytest.param("r3k2r/8/8/8/8/8/8/R3K2R w - - 0 1", id="no-rights"),
    # En passant available for both colours.
    pytest.param("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", id="ep-white"),
    pytest.param("4k3/8/8/8/3pP3/8/8/4K3 b - e3 0 1", id="ep-black"),
    # Promotions, including capture-promotions onto a home rook square.
    pytest.param("r3k2r/1P6/8/8/8/8/1p6/R3K2R w KQkq - 0 1", id="promotions-white"),
    pytest.param("r3k2r/1P6/8/8/8/8/1p6/R3K2R b KQkq - 0 1", id="promotions-black"),
]


def scratch_hash(position: Position) -> int:
    return gen_zobrist_hash(
        position.squares, position.castling_rights, position.side_to_move, position.en_passant_target
    )


def play(fen: str, *uci_moves: str) -> Position:
    """Parse FEN and apply moves given as "e2e4"-style strings (promotion piece not supported)."""
    position = parse_fen(fen)
    for uci in uci_moves:
        position.make_move(Move(alg_sq_to_int(uci[:2]), alg_sq_to_int(uci[2:4])))
    return position


def fen_identity(position: Position) -> str:
    """The parts of a FEN that the hash is supposed to capture: board, side, castling, en passant."""
    return " ".join(to_fen(position).split()[:4])


# ---- keys ----


def test_all_keys_are_distinct_and_nonzero() -> None:
    """768 piece-square keys, 4 castling, 1 side to move, 8 en passant files. A duplicate or zero key makes
    two different facts indistinguishable."""
    keys = [
        *(
            key
            for by_type in PIECE_SQUARE_KEYS.values()
            for by_square in by_type.values()
            for key in by_square.values()
        ),
        *CASTLING_RIGHTS_KEYS.values(),
        WHITE_TO_MOVE_KEY,
        *EN_PASSANT_KEYS.values(),
    ]

    assert len(keys) == 768 + 4 + 1 + 8
    assert len(set(keys)) == len(keys)
    assert 0 not in keys


# ---- incremental == from scratch ----


@pytest.mark.parametrize("fen", [*FENS, *SPECIAL_MOVE_FENS])
def test_incremental_hash_matches_scratch_after_every_pseudo_legal_move(fen: str) -> None:
    position = parse_fen(fen)
    assert position.zobrist_hash == scratch_hash(position), "hash wrong straight after parse_fen"

    for move in generate_pseudo_legal_moves(position):
        undo = position.make_move(move)
        assert position.zobrist_hash == scratch_hash(position), f"{fen} after {move}"
        position.unmake_move(undo)


@pytest.mark.parametrize("fen", [*FENS, *SPECIAL_MOVE_FENS])
def test_incremental_hash_matches_scratch_two_plies_deep(fen: str) -> None:
    """Second-ply moves exercise state the first ply created: a fresh en passant target, rights lost a ply ago."""
    position = parse_fen(fen)
    for first in generate_legal_moves(position):
        first_undo = position.make_move(first)
        for second in generate_legal_moves(position):
            undo = position.make_move(second)
            assert position.zobrist_hash == scratch_hash(position), f"{fen} after {first} {second}"
            position.unmake_move(undo)
        position.unmake_move(first_undo)


@pytest.mark.parametrize("seed", range(20))
def test_incremental_hash_matches_scratch_over_random_games(seed: int) -> None:
    """Long random playouts reach states the fixed positions don't, like rights lost many moves earlier."""
    rng = random.Random(seed)
    position = parse_fen(START_FEN)
    played: list[Move] = []

    for _ in range(120):
        moves = generate_legal_moves(position)
        if not moves:
            break
        move = rng.choice(moves)
        position.make_move(move)
        played.append(move)
        assert position.zobrist_hash == scratch_hash(position), f"seed {seed} after {' '.join(map(repr, played))}"


# ---- what the hash distinguishes ----


def test_transposition_gives_same_hash() -> None:
    """1.Nf3 Nf6 2.Nc3 and 1.Nc3 Nf6 2.Nf3 reach the same position, and must hash the same."""
    a = play(START_FEN, "g1f3", "g8f6", "b1c3")
    b = play(START_FEN, "b1c3", "g8f6", "g1f3")

    assert fen_identity(a) == fen_identity(b)
    assert a.zobrist_hash == b.zobrist_hash


def test_hash_after_moves_matches_hash_of_parsed_fen() -> None:
    """Reaching a position by playing moves and by parsing its FEN must give the same hash."""
    played = play(START_FEN, "e2e4", "c7c5", "g1f3", "d7d6", "e1e2")

    assert played.zobrist_hash == parse_fen(to_fen(played)).zobrist_hash


def test_side_to_move_changes_hash() -> None:
    white = parse_fen(START_FEN)
    black = parse_fen(START_FEN.replace(" w ", " b "))

    assert white.zobrist_hash != black.zobrist_hash


def test_every_castling_rights_combination_hashes_differently() -> None:
    board = "r3k2r/8/8/8/8/8/8/R3K2R w {rights} - 0 1"
    all_rights = "KQkq"
    subsets = ["".join(c) for n in range(5) for c in combinations(all_rights, n)]
    hashes = {rights or "-": parse_fen(board.format(rights=rights or "-")).zobrist_hash for rights in subsets}

    assert len(set(hashes.values())) == 16, hashes


def test_en_passant_target_changes_hash() -> None:
    board = "rnbqkbnr/pppppppp/8/8/3PP3/8/PPP2PPP/RNBQKBNR b KQkq {ep} 0 1"
    hashes = {ep: parse_fen(board.format(ep=ep)).zobrist_hash for ep in ("-", "d3", "e3")}

    assert len(set(hashes.values())) == 3, hashes


def test_en_passant_targets_on_every_file_hash_differently() -> None:
    """Same board and side, en passant target on each of the eight files in turn."""
    board = "4k3/8/8/8/PPPPPPPP/8/8/4K3 b - {ep} 0 1"
    hashes = {f: parse_fen(board.format(ep=f"{f}3")).zobrist_hash for f in "abcdefgh"}

    assert len(set(hashes.values())) == 8, hashes


def test_move_clocks_do_not_change_hash() -> None:
    """The halfmove and fullmove counters aren't part of a position's identity for repetition or the TT."""
    a = parse_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
    b = parse_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 17 42")

    assert a.zobrist_hash == b.zobrist_hash


@pytest.mark.parametrize("seed", range(5))
def test_hash_equality_matches_fen_identity_over_random_games(seed: int) -> None:
    """Over positions from random games, two hashes are equal exactly when the identifying FEN fields are.

    Random games wander back into earlier positions often enough (shuffling pieces) to test both directions.
    """
    rng = random.Random(1000 + seed)
    position = parse_fen(START_FEN)
    seen: dict[str, int] = {fen_identity(position): position.zobrist_hash}

    for _ in range(200):
        moves = generate_legal_moves(position)
        if not moves:
            break
        position.make_move(rng.choice(moves))
        seen.setdefault(fen_identity(position), position.zobrist_hash)
        assert seen[fen_identity(position)] == position.zobrist_hash, "same position, different hash"

    assert len(set(seen.values())) == len(seen), "different positions, same hash"


# ---- history ----


def test_new_position_history_holds_only_its_own_hash() -> None:
    position = parse_fen(START_FEN)

    assert position.zobrist_hash_history == [position.zobrist_hash]


def test_make_pushes_and_unmake_pops_history() -> None:
    position = parse_fen(START_FEN)
    start_hash = position.zobrist_hash

    undo = position.make_move(Move(alg_sq_to_int("e2"), alg_sq_to_int("e4")))
    assert position.zobrist_hash_history == [start_hash, position.zobrist_hash]

    position.unmake_move(undo)
    assert position.zobrist_hash_history == [start_hash]
    assert position.zobrist_hash == start_hash


def test_history_records_a_repetition() -> None:
    """Knights out and back twice: the start position's hash appears three times, at plies 0, 4 and 8."""
    shuffle = ["g1f3", "g8f6", "f3g1", "f6g8"]
    position = play(START_FEN, *shuffle, *shuffle)
    history = position.zobrist_hash_history

    assert len(history) == 9
    assert history[0] == history[4] == history[8] == position.zobrist_hash


def test_separate_positions_do_not_share_history() -> None:
    """Guards against a shared mutable default: each Position must get its own history list."""
    a = parse_fen(START_FEN)
    b = parse_fen(START_FEN)
    a.make_move(Move(alg_sq_to_int("e2"), alg_sq_to_int("e4")))

    assert len(b.zobrist_hash_history) == 1
