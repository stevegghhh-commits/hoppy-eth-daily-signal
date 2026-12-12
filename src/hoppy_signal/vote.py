"""Direction labels and the three-way majority."""

from __future__ import annotations


def direction(predicted: float, reference: float) -> str:
    """Up when the prediction is strictly above the reference price."""
    return "up" if predicted > reference else "down"


def majority(votes: list[str | None]) -> tuple[str | None, int, int]:
    """Majority of up/down votes.

    ``None`` and any other label are left out. An equal split is ``tie``.
    """
    cast = [vote for vote in votes if vote in ("up", "down")]
    ups = sum(vote == "up" for vote in cast)
    downs = sum(vote == "down" for vote in cast)
    if not cast:
        return None, 0, 0
    if ups > downs:
        return "up", ups, downs
    if downs > ups:
        return "down", ups, downs
    return "tie", ups, downs
