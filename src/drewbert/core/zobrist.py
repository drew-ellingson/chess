import random
from dataclasses import fields

from drewbert.core.types import CastlingRights, Color, PieceType

_rng = random.Random(0xD3EB3E7)

PIECE_SQUARE_KEYS = {c: {p: {k: _rng.getrandbits(64) for k in range(64)} for p in PieceType} for c in Color}
CASTLING_RIGHTS_KEYS = {k.name: _rng.getrandbits(64) for k in fields(CastlingRights)}
WHITE_TO_MOVE_KEY = _rng.getrandbits(64)
EN_PASSANT_KEYS = {chr(97 + k): _rng.getrandbits(64) for k in range(8)}
