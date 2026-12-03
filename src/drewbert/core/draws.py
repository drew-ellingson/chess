from drewbert.core.position import Position
from drewbert.core.types import PieceType


def is_repetition(position: Position) -> bool:
    """Returns whether the given position has been achieved previously in the game.
    Uses 2-fold repetition rather than fide-standard 3-fold repetition for efficiency.
    Uses every other move back to halfmove_clock as the lookback window since any repetition must occur since
    last capture and with same side to move."""
    return position.zobrist_hash in position.zobrist_hash_history[-3 : -position.halfmove_clock - 3 : -2]


def is_insufficient_material(position: Position) -> bool:
    """Return whether a position is dead according to FIDE rules.

    The following count as dead:
        - K v k
        - K+N v k
        - K+B v K+b (same color bishop)
        - K+B+B v k+b (same color bishops)

    Note: many piece configurations that return False here have no _forced_ checkmate sequence."""

    # redundant early exit catches almost all cases
    if any(
        k.type in [PieceType.PAWN, PieceType.ROOK, PieceType.QUEEN] and v >= 1
        for k, v in position.remaining_material.items()
    ):
        return False

    knights = sum(v for k, v in position.remaining_material.items() if k.type == PieceType.KNIGHT)
    bishop_squares = [i for i, x in enumerate(position.squares) if x is not None and x.type == PieceType.BISHOP]
    bishop_same_color = len({(x // 8 + x % 8) % 2 for x in bishop_squares}) == 1
    return (
        (len(bishop_squares) >= 1 and knights == 0 and bishop_same_color)
        or (knights == 1 and len(bishop_squares) == 0)
        or (knights == 0 and len(bishop_squares) == 0)
    )
