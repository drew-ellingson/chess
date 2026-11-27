from drewbert.core.position import Position
from drewbert.core.types import Color, PieceType


def is_repetition(position: Position):
    return position.zobrist_hash in position.zobrist_hash_history[:-2]


def is_insufficient_material(position: Position):
    pieces = [p for p in position.squares if p is not None]
    white_pieces = [p for p in pieces if p.color == Color.WHITE]
    black_pieces = [p for p in pieces if p.color != Color.WHITE]

    if any(p.type in (PieceType.ROOK, PieceType.PAWN, PieceType.QUEEN) for p in pieces):
        return False
    # K+B, K+N cases
    if len(white_pieces) > 2 or len(black_pieces) > 2:  # noqa: SIM103
        return False

    return True
