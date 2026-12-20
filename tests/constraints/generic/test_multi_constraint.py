from __future__ import annotations

import pytest

from poetry.core.constraints.generic import AnyConstraint
from poetry.core.constraints.generic import BaseConstraint
from poetry.core.constraints.generic import Constraint
from poetry.core.constraints.generic import EmptyConstraint
from poetry.core.constraints.generic import MultiConstraint
from poetry.core.constraints.generic import UnionConstraint


def test_allows() -> None:
    c = MultiConstraint(Constraint("win32", "!="), Constraint("linux", "!="))

    assert not c.allows(Constraint("win32"))
    assert not c.allows(Constraint("linux"))
    assert c.allows(Constraint("darwin"))


@pytest.mark.parametrize(
    ("constraint", "expected_any", "expected_all"),
    [
        (EmptyConstraint(), False, True),
        (AnyConstraint(), True, False),
        (Constraint("win32"), False, False),
        (Constraint("linux"), False, False),
        (Constraint("darwin"), True, True),
        (Constraint("win32", "!="), True, False),
        (Constraint("linux", "!="), True, False),
        (Constraint("darwin", "!="), True, False),
        (
            UnionConstraint(Constraint("win32"), Constraint("linux")),
            False,
            False,
        ),
        (
            UnionConstraint(
                Constraint("win32"), Constraint("linux"), Constraint("darwin")
            ),
            True,
            False,
        ),
        (
            UnionConstraint(Constraint("darwin"), Constraint("linux")),
            True,
            False,
        ),
        (
            UnionConstraint(Constraint("darwin"), Constraint("osx")),
            True,
            True,
        ),
        (
            UnionConstraint(Constraint("win32", "!="), Constraint("linux", "!=")),
            True,
            False,
        ),
        (
            UnionConstraint(Constraint("darwin", "!="), Constraint("linux", "!=")),
            True,
            False,
        ),
        (
            UnionConstraint(Constraint("darwin", "!="), Constraint("osx", "!=")),
            True,
            False,
        ),
        (
            MultiConstraint(Constraint("win32", "!="), Constraint("linux", "!=")),
            True,
            True,
        ),
        (
            MultiConstraint(
                Constraint("win32", "!="),
                Constraint("linux", "!="),
                Constraint("darwin", "!="),
            ),
            True,
            True,
        ),
        (
            MultiConstraint(Constraint("darwin", "!="), Constraint("linux", "!=")),
            True,
            False,
        ),
        (
            MultiConstraint(Constraint("darwin", "!="), Constraint("osx", "!=")),
            True,
            False,
        ),
    ],
)
def test_allows_any_and_allows_all(
    constraint: BaseConstraint, expected_any: bool, expected_all: bool
) -> None:
    c = MultiConstraint(Constraint("win32", "!="), Constraint("linux", "!="))
    assert c.allows_any(constraint) == expected_any
    assert c.allows_all(constraint) == expected_all


@pytest.mark.parametrize(
    "excluded",
    [
        ("darwin", "linux"),  # "win" in "darwin"
        ("win32", "linux"),
        ("linux", "freebsd"),
        ("darwin", "win32"),
    ],
)
@pytest.mark.parametrize("platform", ["win32", "darwin", "linux", "cygwin", "freebsd"])
def test_union_with_in_constraint_matches_unsimplified_union(
    excluded: tuple[str, ...], platform: str
) -> None:
    # "darwin" contains "win", so the "in" constraint allows values that the
    # multi constraint excludes.
    multi = MultiConstraint(*(Constraint(v, "!=") for v in excluded))
    in_constraint = Constraint("win", "in")
    value = Constraint(platform)

    result = multi.union(in_constraint)

    assert result.allows(value) == (multi.allows(value) or in_constraint.allows(value))


@pytest.mark.parametrize(
    ("excluded", "other", "expected"),
    [
        # "bsd" is in none of the excluded values, so "not in" allows all of them
        (("darwin", "linux"), Constraint("bsd", "not in"), AnyConstraint()),
        # "linux" not in "linux" is false, so "linux" stays excluded
        (("darwin", "linux"), Constraint("linux", "not in"), Constraint("linux", "!=")),
        # "win" in "darwin" is true, so only "linux" stays excluded
        (("darwin", "linux"), Constraint("win", "in"), Constraint("linux", "!=")),
        # same value as an excluded one
        (("darwin", "win"), Constraint("win", "in"), AnyConstraint()),
        # "dar" not in "win" is true, so only "darwin" stays excluded
        (("darwin", "win"), Constraint("dar", "not in"), Constraint("darwin", "!=")),
        # nothing changes: "zzz" is in no excluded value
        (
            ("darwin", "linux"),
            Constraint("zzz", "in"),
            MultiConstraint(Constraint("darwin", "!="), Constraint("linux", "!=")),
        ),
    ],
)
def test_union_with_in_and_not_in_constraint(
    excluded: tuple[str, ...], other: Constraint, expected: BaseConstraint
) -> None:
    multi = MultiConstraint(*(Constraint(v, "!=") for v in excluded))

    assert multi.union(other) == expected


def test_union_keeps_unsimplified_union_if_not_only_exclusions() -> None:
    multi = MultiConstraint(Constraint("darwin", "not in"), Constraint("linux", "!="))
    other = Constraint("win", "in")

    assert multi.union(other) == UnionConstraint(multi, other)


@pytest.mark.parametrize(
    "constraints",
    [
        (("darwin", "!="), ("linux", "!=")),
        (("win32", "!="), ("linux", "!="), ("freebsd", "!=")),
        (("darwin", "!="), ("win32", "!=")),
        (("darwin", "not in"), ("linux", "!=")),
        (("win", "not in"), ("linux", "not in")),
    ],
)
@pytest.mark.parametrize("operator", ["==", "!=", "in", "not in"])
@pytest.mark.parametrize("value", ["win", "win32", "darwin", "linux", "bsd", "zzz"])
def test_union_allows_what_either_side_allows(
    constraints: tuple[tuple[str, str], ...], operator: str, value: str
) -> None:
    multi = MultiConstraint(*(Constraint(v, op) for v, op in constraints))
    other = Constraint(value, operator)

    for union in (multi.union(other), other.union(multi)):
        for platform in ("win32", "darwin", "linux", "cygwin", "freebsd"):
            p = Constraint(platform)
            assert union.allows(p) == (multi.allows(p) or other.allows(p))
