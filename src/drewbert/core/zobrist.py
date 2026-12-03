"""This module contains the information necessary to generate zobrist hash keys from any arbitrary position
The keys used are custom-generated and are incompatible with python-chess polyglot keys"""

import random
from dataclasses import fields

from drewbert.core.types import CastlingRights, Color, Piece, PieceType, Square

# generator is used so keys across runs are stable
_rng = random.Random(0xD3EB3E7)

PIECE_SQUARE_KEYS = {c: {p: {k: _rng.getrandbits(64) for k in range(64)} for p in PieceType} for c in Color}
CASTLING_RIGHTS_KEYS = {k.name: _rng.getrandbits(64) for k in fields(CastlingRights)}
WHITE_TO_MOVE_KEY = _rng.getrandbits(64)
EN_PASSANT_KEYS = {chr(97 + k): _rng.getrandbits(64) for k in range(8)}


def gen_zobrist_hash(
    squares: list[Piece | None], castling_rights: CastlingRights, side_to_move: Color, en_passant_target: Square | None
) -> int:
    """Create zobrist hash given the components of a given position."""
    zhash = 0
    for sq, piece in enumerate(squares):
        if piece is not None:
            zhash ^= PIECE_SQUARE_KEYS[piece.color][piece.type][sq]  # xor in piece-square key

    for cr in fields(castling_rights):
        if getattr(castling_rights, cr.name):
            zhash ^= CASTLING_RIGHTS_KEYS[cr.name]  # xor in castling rights key

    if side_to_move == Color.WHITE:
        zhash ^= WHITE_TO_MOVE_KEY  # xor in white_to_move

    if en_passant_target:
        ep_file = chr(en_passant_target % 8 + 97)
        zhash ^= EN_PASSANT_KEYS[ep_file]

    return zhash
