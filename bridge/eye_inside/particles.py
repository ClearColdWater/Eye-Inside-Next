"""Read-only snapshots of the final weighted strongholds from one bootstrap."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from enum import IntEnum
from math import fsum, isfinite
from struct import Struct
from typing import NamedTuple


class PieceType(IntEnum):
    """Generation types shared with Stronghold.get_piece, distinct from observation outcomes."""

    CHEST_CORRIDOR = 0
    SMALL_CORRIDOR = 1
    FIVE_WAY_CROSSING = 2
    LEFT_TURN = 3
    RIGHT_TURN = 4
    ROOM_CROSSING = 5
    LIBRARY = 6
    PORTAL_ROOM = 7
    PRISON_CELL = 8
    SPIRAL_STAIRS = 9
    STRAIGHT_STAIRS = 10
    BRANCHABLE_CORRIDOR = 11
    STARTER_STAIRS = 12


class Piece(NamedTuple):
    """One generated room. Missing tree links and the root's child slot are -1."""

    id: int
    piece_type: PieceType
    depth: int
    direction: int
    door: int
    custom_data: int
    expand_order: int
    parent: int
    which_child: int
    children: tuple[int, ...]
    box: tuple[int, ...]
    attempted_sides: tuple[bool, ...]
    ancestry_hash: int


# Native byte order and fixed widths, matching cpp/sampling/particles.hpp.
_PIECE = Struct("=20hQ")


@dataclass(frozen=True, slots=True)
class _Pieces(Sequence[Piece]):
    """Decode only the rooms a statistic uses, even for very large populations."""

    data: bytes = field(repr=False)

    def __len__(self):
        return len(self.data) // _PIECE.size

    def __getitem__(self, index):
        if isinstance(index, slice):
            return tuple(self[i] for i in range(*index.indices(len(self))))
        if index < 0:
            index += len(self)
        if not 0 <= index < len(self):
            raise IndexError("Piece index out of range")
        row = _PIECE.unpack_from(self.data, index * _PIECE.size)
        return Piece(index, PieceType(row[0]), *row[1:8], row[8:13], row[13:19],
                     tuple(bool(row[19] & mask) for mask in (1, 2, 4, 8)), row[20])


@dataclass(frozen=True, slots=True)
class Particle:
    """A final particle with normalized weight and a complete sampled room tree."""

    index: int
    weight: float
    ancestor_id: int
    portal_index: int
    observation_map: tuple[int | None, ...]
    pieces: Sequence[Piece] = field(repr=False)

    @property
    def portal(self) -> Piece:
        return self.pieces[self.portal_index]

    def observed(self, index: int) -> Piece | None:
        """Map an observation node to its room, or None for an absent room."""
        piece = self.observation_map[index]
        return None if piece is None else self.pieces[piece]


class Posterior(tuple[Particle, ...]):
    """Positive-weight final particles, in slot order. Empty when the filter dies out."""

    @classmethod
    def _from_rows(cls, rows):
        return cls(Particle(slot, weight, ancestor, portal,
                            tuple(None if i == -1 else i for i in mapped), _Pieces(data))
                   for slot, weight, ancestor, portal, mapped, data in rows)

    def moment(self, fn: Callable[[Particle], float | None]) -> tuple[float, float, float]:
        """Weighted (mass, first moment, second moment) for PosteriorStatistics.add.

        Return None from fn to condition on the remaining particles. Return a bool
        to estimate the probability of an event.
        """
        pairs = []
        for particle in self:
            value = fn(particle)
            if value is not None:
                x = float(value)
                if not isfinite(x):
                    raise ValueError("Expected a finite statistic or None")
                pairs.append((particle.weight, x))
        return (fsum(w for w, x in pairs), fsum(w * x for w, x in pairs),
                fsum(w * x * x for w, x in pairs))

    def mean(self, fn: Callable[[Particle], float | None]) -> float | None:
        """Weighted mean, or None if the selected particles have zero mass."""
        mass, first, _ = self.moment(fn)
        return first / mass if mass else None
