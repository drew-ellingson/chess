"""Draw detection inside search: repeated positions and insufficient material score as a draw (0).

Each repetition position is built so that draw detection changes the move. Both were checked against the
search before draw detection existed, and both chose the other move:

- Losing side: Black is down a queen, and its rook is attacked. Without draw detection the best is to save
  the rook (-400). The repeating king move leaves the rook en prise (-900), but with detection it's a draw
  (0), so Black should take it.
- Winning side: Black is a queen up and every move scores the same on material. The repeating king move is
  the first one generated, so without detection the tie goes to the repeat. With detection it scores 0
  against +900, so Black must avoid it. This one relies on move-generation order to fail without detection.
  If movegen order changes it still checks the right thing, it just can't fail without draw detection.

All tests use the material-only eval, so the scores are exact and don't move when PSTs change. If you add
contempt later, the expected draw score here changes from 0 to whatever a draw is worth to the side to move.
"""

from drewbert.adapters.fen import alg_sq_to_int, parse_fen
from drewbert.core.move import Move
from drewbert.core.movegen import generate_legal_moves
from drewbert.core.position import Position
from drewbert.eval.eval import materialistic_position_eval
from drewbert.search.negamax import CHECKMATE_SCORE, best_move, negamax, quiescence
from drewbert.search.types import SearchContext

DRAW_SCORE = -30  # contempt

# White queen against Black rook, and the rook on b5 is attacked. After 1.Ke1 Kg8 2.Kd1, Black to move:
# ...Kh8 recreates the start position. Moving the rook keeps Black at -400. Today's search plays Rc5.
LOSING_SIDE_FEN = "7k/8/8/1r6/Q7/8/8/3K4 w - - 0 1"
LOSING_SIDE_HISTORY = ["d1e1", "h8g8", "e1d1"]
LOSING_SIDE_REPEAT = "g8h8"

# Black is a queen up. After 1.Ke6 Ka1 2.Kd6, Black to move: ...Kb1 recreates the start position, and it is
# Black's first generated move.
WINNING_SIDE_FEN = "7q/8/3K4/8/8/8/8/1k6 w - - 0 1"
WINNING_SIDE_HISTORY = ["d6e6", "b1a1", "e6d6"]
WINNING_SIDE_REPEAT = "a1b1"

# White king in check from an undefended rook. Kxe2 leaves king and knight against a lone king: a draw,
# though the material count says +300 for White. Kd1 and Kf1 keep White 200 down.
CAPTURE_INTO_DEAD_DRAW_FEN = "4k3/8/8/7N/8/8/4r3/4K3 w - - 0 1"


def play(fen: str, *uci_moves: str) -> Position:
    position = parse_fen(fen)
    for uci in uci_moves:
        position.make_move(Move(alg_sq_to_int(uci[:2]), alg_sq_to_int(uci[2:4])))
    return position


# ---- repetition ----


def test_losing_side_steers_into_a_repetition() -> None:
    position = play(LOSING_SIDE_FEN, *LOSING_SIDE_HISTORY)

    result = best_move(position, materialistic_position_eval, SearchContext(depth_limit=2))

    assert repr(result.move) == LOSING_SIDE_REPEAT


def test_winning_side_avoids_a_repetition() -> None:
    position = play(WINNING_SIDE_FEN, *WINNING_SIDE_HISTORY)

    result = best_move(position, materialistic_position_eval, SearchContext(depth_limit=2))

    assert result.move is not None
    assert repr(result.move) != WINNING_SIDE_REPEAT


def test_repeated_position_below_the_root_scores_as_a_draw() -> None:
    """A node at ply 1 or deeper that repeats an earlier position returns the draw score without searching.

    The value is from the point of view of the side to move at the draw node. DRAW_SCORE is what the draw is
    worth to the side that moved into it, so the node itself returns the negation. With contempt, that is
    what makes both sides reluctant to enter a draw."""
    position = play(LOSING_SIDE_FEN, *LOSING_SIDE_HISTORY, LOSING_SIDE_REPEAT)

    result = negamax(position, materialistic_position_eval, SearchContext(depth_limit=2), depth=2, plies_from_root=1)

    assert result.val == -DRAW_SCORE
    assert result.pv == []


def test_repeated_position_at_the_root_is_still_searched() -> None:
    """The root has to produce a move, so it is never cut short as a draw, even if it is itself a repeat.
    White is a queen up here, so a real search scores it far above 0."""
    position = play(LOSING_SIDE_FEN, *LOSING_SIDE_HISTORY, LOSING_SIDE_REPEAT)

    result = negamax(position, materialistic_position_eval, SearchContext(depth_limit=2), depth=2, plies_from_root=0)

    assert result.val > 800
    assert result.pv, "the root should return a line, not an empty draw result"


def test_best_move_returns_a_legal_move_in_an_already_repeated_position() -> None:
    position = play("4k3/8/8/8/8/8/8/R3K3 w - - 0 1", "a1a2", "e8d8", "a2a1", "d8e8", "a1a2", "e8d8", "a2a1", "d8e8")
    legal = {repr(m) for m in generate_legal_moves(position)}

    result = best_move(position, materialistic_position_eval, SearchContext(depth_limit=2))

    assert repr(result.move) in legal


# ---- insufficient material ----


def test_capture_into_insufficient_material_scores_as_a_draw() -> None:
    """Kxe2 is still White's best move, but it is worth a draw, not +300."""
    position = parse_fen(CAPTURE_INTO_DEAD_DRAW_FEN)

    result = negamax(position, materialistic_position_eval, SearchContext(depth_limit=1), depth=1)

    assert result.val == DRAW_SCORE
    assert repr(result.pv[0]) == "e1e2"


def test_quiescence_scores_a_capture_into_insufficient_material_as_a_draw() -> None:
    """Insufficient material usually appears through a capture, and captures past the horizon happen in
    quiescence. This pins down that quiescence checks for it too. It's a design choice: if you decide the
    piece count isn't worth paying at every quiescence node, delete this test rather than the check above."""
    value = quiescence(
        position=parse_fen(CAPTURE_INTO_DEAD_DRAW_FEN),
        position_evaluator=materialistic_position_eval,
        context=SearchContext(depth_limit=1),
        alpha=-CHECKMATE_SCORE,
        beta=CHECKMATE_SCORE,
        plies_from_root=0,
    )

    assert value == DRAW_SCORE


def test_insufficient_material_at_the_root_is_still_searched() -> None:
    """Like a repetition, a dead position at the root still has to produce a move: the root is never cut short.
    Every child is dead too, so the value is the draw score as seen by the side to move."""
    position = parse_fen("4k3/8/8/8/8/8/8/4KN2 w - - 0 1")

    result = negamax(position, materialistic_position_eval, SearchContext(depth_limit=2), depth=2, plies_from_root=0)

    assert result.pv, "the root should return a line, not an empty draw result"
    assert result.val == DRAW_SCORE


def test_winning_two_bishop_ending_at_the_root_is_not_scored_as_a_draw() -> None:
    """Bishops on c1 (dark) and c2 (light) force mate. A colour check based on square-index parity sees two even
    indices, calls the bishops same-coloured and the position dead, and drewbert stops playing for the win."""
    position = parse_fen("4k3/8/8/8/8/8/2B5/2B1K3 w - - 0 1")

    result = negamax(position, materialistic_position_eval, SearchContext(depth_limit=2), depth=2, plies_from_root=0)

    assert result.pv
    assert result.val > 500, "two bishops up should score as two bishops up, not as a draw"


def test_repeated_position_at_the_horizon_scores_as_a_draw() -> None:
    """Insufficient material is left to quiescence at depth 0, but quiescence doesn't check repetition. So
    negamax has to keep checking repetition at the horizon itself."""
    position = play(LOSING_SIDE_FEN, *LOSING_SIDE_HISTORY, LOSING_SIDE_REPEAT)

    result = negamax(position, materialistic_position_eval, SearchContext(depth_limit=1), depth=0, plies_from_root=1)

    assert result.val == -DRAW_SCORE
    assert result.pv == []


def test_best_move_returns_a_legal_move_with_insufficient_material_at_the_root() -> None:
    position = parse_fen("4k3/8/8/8/8/8/8/4KN2 w - - 0 1")
    legal = {repr(m) for m in generate_legal_moves(position)}

    result = best_move(position, materialistic_position_eval, SearchContext(depth_limit=2))

    assert repr(result.move) in legal
