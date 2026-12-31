from __future__ import annotations

import os

from typing import TYPE_CHECKING

import pytest

from poetry.core.constraints.generic import UnionConstraint
from poetry.core.constraints.generic import parse_constraint as parse_generic_constraint
from poetry.core.constraints.version import parse_constraint as parse_version_constraint
from poetry.core.version.markers import AnyMarker
from poetry.core.version.markers import AtomicMarkerUnion
from poetry.core.version.markers import EmptyMarker
from poetry.core.version.markers import InvalidMarkerError
from poetry.core.version.markers import MarkerUnion
from poetry.core.version.markers import MultiMarker
from poetry.core.version.markers import SingleMarker
from poetry.core.version.markers import cnf
from poetry.core.version.markers import dnf
from poetry.core.version.markers import intersection
from poetry.core.version.markers import parse_marker
from poetry.core.version.markers import union


if TYPE_CHECKING:
    from poetry.core.version.markers import BaseMarker

EMPTY = "<empty>"


@pytest.mark.parametrize(
    "marker",
    [
        'python_version >= "3.6" and python_version < "3.9"',
        'python_version >= "3.0" and python_version < "4.0"',
        'python_version >= "3" and python_version < "4"',
        'sys_platform == "linux" or sys_platform == "win32"',
        'sys_platform == "win32" or sys_platform == "linux"',
        (
            'sys_platform == "linux" or sys_platform == "win32"'
            ' or sys_platform == "darwin"'
        ),
        (
            'python_version >= "3.6" and extra == "foo"'
            ' or implementation_name == "pypy" and extra == "bar"'
        ),
        (
            'python_version < "3.9" or python_version >= "3.10"'
            ' and sys_platform == "linux" or sys_platform == "win32"'
        ),
        (
            'sys_platform == "win32" and python_version < "3.6" or sys_platform =='
            ' "linux" and python_version < "3.6" and python_version >= "3.3" or'
            ' sys_platform == "darwin" and python_version < "3.3"'
        ),
        # "extra" is a special marker that can have multiple values at the same time.
        # Thus, "extra == 'a' and extra == 'b'" is not empty.
        # Further, "extra == 'a' and extra != 'b'" cannot be simplified
        # because it has the meaning "extra 'a' must and extra 'b' must not be active"
        'extra == "a" and extra == "b"',
        'extra == "a" and extra != "b"',
        'extra != "a" and extra == "b"',
        'extra != "a" and extra != "b"',
        'extra == "a" and extra == "b" and extra != "c" and extra != "d"',
        'extra == "a" or extra == "b"',
        'extra == "a" or extra != "b"',
        'extra != "a" or extra == "b"',
        'extra != "a" or extra != "b"',
        'extra == "a" or extra == "b" or extra != "c" or extra != "d"',
        # String comparison markers
        '"tegra" in platform_release',
        '"tegra" not in platform_release',
        '"tegra" in platform_release or "rpi-v8" in platform_release',
        '"tegra" not in platform_release and "rpi-v8" not in platform_release',
        # Mixed version and string comparison
        'platform_release != "1" and "a" not in platform_release',
        '"a" not in platform_release or platform_release != "1"',
        # extra starting with "in"
        'extra == "in1" or extra == "in2"',
        'extra == "in1" and extra == "in2"',
    ],
)
def test_parse_marker(marker: str) -> None:
    assert str(parse_marker(marker)) == marker


@pytest.mark.parametrize(
    ("marker", "valid"),
    [
        ('platform_release != "4.9.253-tegra"', True),
        ('python_version != "4.9.253-tegra"', False),
    ],
)
def test_parse_marker_non_python_versions(marker: str, valid: bool) -> None:
    if valid:
        assert str(parse_marker(marker)) == marker
    else:
        with pytest.raises(InvalidMarkerError):
            parse_marker(marker)


@pytest.mark.parametrize(
    ("marker", "expected_name", "expected_constraint"),
    [
        ('sys_platform == "darwin"', "sys_platform", "darwin"),
        ('sys_platform === "darwin"', "sys_platform", "darwin"),
        ('python_version == "3.9"', "python_version", "3.9"),
        (
            'python_version in "2.7, 3.0, 3.1"',
            "python_version",
            ">=2.7,<2.8 || >=3.0,<3.2",
        ),
        ('"2.7" in python_version', "python_version", ">=2.7,<2.8"),
        (
            'python_version not in "2.7, 3.0, 3.1"',
            "python_version",
            "<2.7 || >=2.8,<3.0 || >=3.2",
        ),
        (
            (
                "platform_machine in 'x86_64 X86_64 aarch64 AARCH64 ppc64le PPC64LE"
                " amd64 AMD64 win32 WIN32'"
            ),
            "platform_machine",
            (
                "x86_64 || X86_64 || aarch64 || AARCH64 || ppc64le || PPC64LE || amd64"
                " || AMD64 || win32 || WIN32"
            ),
        ),
        (
            (
                "platform_machine not in 'x86_64 X86_64 aarch64 AARCH64 ppc64le PPC64LE"
                " amd64 AMD64 win32 WIN32'"
            ),
            "platform_machine",
            (
                "!=x86_64, !=X86_64, !=aarch64, !=AARCH64, !=ppc64le, !=PPC64LE,"
                " !=amd64, !=AMD64, !=win32, !=WIN32"
            ),
        ),
        (
            'platform_machine not in "aarch64|loongarch64"',
            "platform_machine",
            "!=aarch64, !=loongarch64",
        ),
        ('"tegra" not in platform_release', "platform_release", "'tegra' not in"),
        ('"rpi-v8" in platform_release', "platform_release", "'rpi-v8' in"),
        ('"arm" not in platform_version', "platform_version", "'arm' not in"),
        ('"arm" in platform_version', "platform_version", "'arm' in"),
    ],
)
def test_parse_single_marker(
    marker: str, expected_name: str, expected_constraint: str
) -> None:
    m = parse_marker(marker)

    assert isinstance(m, SingleMarker)
    assert m.name == expected_name
    assert str(m.constraint) == expected_constraint


def test_single_marker_normalisation() -> None:
    m1 = SingleMarker("python_version", ">=3.6")
    m2 = SingleMarker("python_version", ">= 3.6")
    assert m1 == m2
    assert hash(m1) == hash(m2)


@pytest.mark.parametrize(
    ("marker_string", "expected"),
    [
        ('"3.8" < python_version', 'python_version > "3.8"'),
        ('"3.8" <= python_version', 'python_version >= "3.8"'),
        ('"3.13" > python_version', 'python_version < "3.13"'),
        ('"3.13" >= python_version', 'python_version <= "3.13"'),
        ('"3.12" == python_version', 'python_version == "3.12"'),
        ('"3.12" != python_version', 'python_version != "3.12"'),
        ("'3.12.1' <= python_full_version", 'python_full_version >= "3.12.1"'),
        ('"linux" == sys_platform', 'sys_platform == "linux"'),
        ('"cpython" != implementation_name', 'implementation_name != "cpython"'),
        ('"6.0" <= platform_release', 'platform_release >= "6.0"'),
        ('"test" == extra', 'extra == "test"'),
        (
            '"3.8" < python_version and "linux" == sys_platform',
            'python_version > "3.8" and sys_platform == "linux"',
        ),
    ],
)
def test_parse_marker_with_value_on_the_left(marker_string: str, expected: str) -> None:
    # PEP 508 allows the quoted value on either side of a comparison.
    marker = parse_marker(marker_string)

    assert marker == parse_marker(expected)
    assert str(marker) == expected


@pytest.mark.parametrize(
    ("marker_string", "environment", "expected"),
    [
        ('"3.8" < python_version', {"python_version": "3.12"}, True),
        ('"3.8" < python_version', {"python_version": "3.8"}, False),
        ('"3.13" > python_version', {"python_version": "3.12"}, True),
        ('"3.13" > python_version', {"python_version": "3.13"}, False),
        ('"linux" == sys_platform', {"sys_platform": "linux"}, True),
        ('"linux" == sys_platform', {"sys_platform": "win32"}, False),
    ],
)
def test_validate_marker_with_value_on_the_left(
    marker_string: str, environment: dict[str, str], expected: bool
) -> None:
    assert parse_marker(marker_string).validate(environment) is expected


@pytest.mark.parametrize(
    "marker_string",
    [
        # `~=` has no mirrored form, and `===` is not supported in either order.
        '"3.8" ~= python_version',
        '"3.8" === python_version',
        # Ordering an extra is invalid in either order (`extra > "a"` is rejected too).
        '"a" < extra',
    ],
)
def test_parse_marker_with_value_on_the_left_stays_invalid(marker_string: str) -> None:
    with pytest.raises(InvalidMarkerError):
        parse_marker(marker_string)


@pytest.mark.parametrize("operator", ["==", "!="])
def test_single_marker_with_spaces(operator: str) -> None:
    value = "#1 SMP Wed Jun 16 20:00:10 PDT 2021"
    marker_string = f'platform_version {operator} "{value}"'
    marker = parse_marker(marker_string)

    assert str(marker) == marker_string
    assert marker.validate({"platform_version": value}) == (operator == "==")
    assert marker.validate({"platform_version": "another kernel"}) == (operator == "!=")
    assert marker.intersect(marker.invert()).is_empty()
    assert marker.union(marker.invert()).is_any()


@pytest.mark.parametrize("operator", ["in", "not in"])
@pytest.mark.parametrize(
    "value",
    [
        "#1 SMP, kernel",
        "kernel|other",
        "kernel||other",
        "!=kernel",
        "==kernel",
        " kernel ",
        "",
        "*",
        "other",
    ],
)
def test_marker_validate_literal_environment_membership(
    operator: str, value: str
) -> None:
    marker = parse_marker(f'"kernel" {operator} platform_version')
    expected = ("kernel" in value) == (operator == "in")
    environment = {"platform_version": value}

    assert marker.validate(environment) == expected
    assert marker.apply(environment) == (AnyMarker() if expected else EmptyMarker())


@pytest.mark.parametrize(
    "expression",
    ['os_name == "posix"', 'os_name == "posix" or os_name == "nt"'],
)
@pytest.mark.parametrize(
    "value",
    ["posix", " posix", "posix ", "!=posix", "posix,nt", "posix|nt", "", "*"],
)
def test_marker_validate_literal_environment_equality(
    expression: str, value: str
) -> None:
    marker = parse_marker(expression)
    expected = value == "posix"
    environment = {"os_name": value}

    assert marker.validate(environment) == expected
    assert marker.apply(environment) == (AnyMarker() if expected else EmptyMarker())


def test_single_marker_intersect() -> None:
    m = parse_marker('sys_platform == "darwin"')

    intersection = m.intersect(parse_marker('implementation_name == "cpython"'))
    assert (
        str(intersection)
        == 'sys_platform == "darwin" and implementation_name == "cpython"'
    )

    m = parse_marker('python_version >= "3.4"')

    intersection = m.intersect(parse_marker('python_version < "3.6"'))
    assert str(intersection) == 'python_version >= "3.4" and python_version < "3.6"'


@pytest.mark.parametrize(
    ("marker1", "marker2"),
    [
        ('sys_platform == "win32"', 'sys_platform == "linux"'),
        ('sys_platform != "win32"', 'sys_platform == "win32"'),
        ('python_version >= "3.6"', 'python_version < "3.6"'),
        ('python_version == "3.6"', 'python_version == "3.7"'),
        ('python_version > "3.6"', 'python_version <= "3.6"'),
        ('python_version > "3.6"', 'python_version < "3.6"'),
        ('python_version > "3.6"', 'python_version < "3.7"'),
    ],
)
def test_single_marker_intersect_is_empty(marker1: str, marker2: str) -> None:
    assert parse_marker(marker1).intersect(parse_marker(marker2)).is_empty()


@pytest.mark.parametrize(
    ("marker1", "marker2", "expected"),
    [
        ('python_version < "3.6"', 'python_version < "3.4"', 'python_version < "3.4"'),
        (
            'python_version >= "3.6"',
            'python_version < "3.7"',
            'python_version == "3.6"',
        ),
    ],
)
def test_single_marker_intersect_is_single_marker(
    marker1: str, marker2: str, expected: str
) -> None:
    m = parse_marker(marker1)

    intersection = m.intersect(parse_marker(marker2))
    assert str(intersection) == expected


def test_single_marker_intersect_with_multi() -> None:
    m = parse_marker('sys_platform == "darwin"')

    intersection = m.intersect(
        parse_marker('implementation_name == "cpython" and python_version >= "3.6"')
    )
    assert (
        str(intersection)
        == 'implementation_name == "cpython" and python_version >= "3.6" and'
        ' sys_platform == "darwin"'
    )


def test_single_marker_intersect_with_multi_with_duplicate() -> None:
    m = parse_marker('python_version < "4.0"')

    intersection = m.intersect(
        parse_marker('sys_platform == "darwin" and python_version < "4.0"')
    )
    assert str(intersection) == 'sys_platform == "darwin" and python_version < "4.0"'


def test_single_marker_intersect_with_multi_compacts_constraint() -> None:
    m = parse_marker('python_version < "3.6"')

    intersection = m.intersect(
        parse_marker('implementation_name == "cpython" and python_version < "3.4"')
    )
    assert (
        str(intersection)
        == 'implementation_name == "cpython" and python_version < "3.4"'
    )


def test_single_marker_intersect_with_atomic_multi_marker_with_same_value() -> None:
    m = parse_marker('"arm" not in platform_machine')

    intersection = m.intersect(
        parse_marker('platform_machine != "aarch64" and platform_machine != "arm"')
    )
    assert not intersection.is_empty()
    assert intersection.validate({"platform_machine": "x86_64"})
    assert not intersection.validate({"platform_machine": "armv7l"})


def test_single_marker_intersect_with_union_leads_to_single_marker() -> None:
    m = parse_marker('python_version >= "3.6"')

    intersection = m.intersect(
        parse_marker('python_version < "3.6" or python_version >= "3.7"')
    )
    assert str(intersection) == 'python_version >= "3.7"'


def test_single_marker_intersect_with_union_leads_to_empty() -> None:
    m = parse_marker('python_version == "3.7"')

    intersection = m.intersect(
        parse_marker('python_version < "3.7" or python_version >= "3.8"')
    )
    assert intersection.is_empty()


def test_single_marker_not_in_python_intersection() -> None:
    m = parse_marker('python_version not in "2.7, 3.0, 3.1"')

    intersection = m.intersect(
        parse_marker('python_version not in "2.7, 3.0, 3.1, 3.2"')
    )
    assert str(intersection) == 'python_version not in "2.7, 3.0, 3.1, 3.2"'


def test_single_marker_intersect_python_version_only_major() -> None:
    m = parse_marker('python_version >= "3"')
    m2 = parse_marker('python_version < "4"')
    intersection = m.intersect(m2)
    assert str(intersection) == 'python_version >= "3" and python_version < "4"'


@pytest.mark.parametrize(
    ("marker1", "marker2", "expected"),
    [
        # same value
        ('extra == "a"', 'extra == "a"', 'extra == "a"'),
        ('extra == "a"', 'extra != "a"', "<empty>"),
        ('extra != "a"', 'extra == "a"', "<empty>"),
        ('extra != "a"', 'extra != "a"', 'extra != "a"'),
        # different values
        ('extra == "a"', 'extra == "b"', 'extra == "a" and extra == "b"'),
        ('extra == "a"', 'extra != "b"', 'extra == "a" and extra != "b"'),
        ('extra != "a"', 'extra == "b"', 'extra != "a" and extra == "b"'),
        ('extra != "a"', 'extra != "b"', 'extra != "a" and extra != "b"'),
        # AtomicMultiMarker
        (
            'extra == "a" and extra == "b"',
            'extra == "c"',
            'extra == "a" and extra == "b" and extra == "c"',
        ),
        (
            'extra != "a" and extra != "b"',
            'extra != "c"',
            'extra != "a" and extra != "b" and extra != "c"',
        ),
        (
            'extra != "a" and extra != "b"',
            'extra == "c"',
            'extra != "a" and extra != "b" and extra == "c"',
        ),
        (
            'extra == "a" and extra == "b"',
            'extra != "c"',
            'extra == "a" and extra == "b" and extra != "c"',
        ),
        (
            'extra == "a" and extra == "b"',
            'extra == "a" and extra == "b"',
            'extra == "a" and extra == "b"',
        ),
        (
            'extra == "a" and extra == "b"',
            'extra == "b" and extra == "a"',
            'extra == "a" and extra == "b"',
        ),
        (
            'extra == "a" and extra == "b"',
            'extra == "a" and extra == "b" and extra == "c"',
            'extra == "a" and extra == "b" and extra == "c"',
        ),
        (
            'extra == "a" and extra == "b" and extra == "c" and extra == "d"',
            'extra == "a" and extra == "b"',
            'extra == "a" and extra == "b" and extra == "c" and extra == "d"',
        ),
        (
            'extra == "a" and extra == "b"',
            'extra == "c" and extra != "d"',
            'extra == "a" and extra == "b" and extra == "c" and extra != "d"',
        ),
        ('extra != "a" and extra != "b"', 'extra == "a"', "<empty>"),
        ('extra != "a" and extra == "b"', 'extra == "a" and extra == "c"', "<empty>"),
        (
            'extra != "a" and extra != "b"',
            'extra != "a"',
            'extra != "a" and extra != "b"',
        ),
        (
            'extra == "a" and extra != "b"',
            'extra == "a"',
            'extra == "a" and extra != "b"',
        ),
        # AtomicMarkerUnion
        (
            'extra == "a" or extra == "b"',
            'extra == "c"',
            '(extra == "a" or extra == "b") and extra == "c"',
        ),
        (
            'extra == "a" or extra == "b"',
            'extra != "c"',
            '(extra == "a" or extra == "b") and extra != "c"',
        ),
        ('extra == "a" or extra == "b"', 'extra == "a"', 'extra == "a"'),
        ('extra != "a" or extra == "b"', 'extra != "a"', 'extra != "a"'),
        (
            'extra == "a" or extra == "b"',
            'extra != "a"',
            'extra == "b" and extra != "a"',
        ),
        (
            'extra == "a" or extra == "b"',
            'extra == "a" or extra == "b"',
            'extra == "a" or extra == "b"',
        ),
        (
            'extra == "a" or extra == "b"',
            'extra == "b" or extra == "a"',
            'extra == "a" or extra == "b"',
        ),
        (
            'extra == "a" or extra == "b"',
            'extra == "a" or extra == "b" or extra == "c"',
            'extra == "a" or extra == "b"',
        ),
        (
            'extra == "a" or extra == "b" or extra == "c" or extra == "d"',
            'extra == "a" or extra == "b"',
            'extra == "a" or extra == "b"',
        ),
        (
            'extra == "a" or extra == "b"',
            'extra == "a" or extra != "c"',
            '(extra == "a" or extra == "b") and (extra == "a" or extra != "c")',
        ),
        # AtomicMultiMarker and AtomicMarkerUnion
        (
            'extra != "a" and extra != "b"',
            'extra == "a" or extra == "b"',
            "<empty>",
        ),
        (
            'extra != "a" and extra != "b"',
            'extra == "a" or extra == "c"',
            'extra == "c" and extra != "a" and extra != "b"',
        ),
        (
            'extra == "a" and extra == "b"',
            'extra == "a" or extra == "b"',
            'extra == "a" and extra == "b"',
        ),
        (
            'extra == "a" or extra == "b"',
            'extra == "a" and extra == "b"',
            'extra == "a" and extra == "b"',
        ),
    ],
)
def test_single_marker_intersect_extras(
    marker1: str, marker2: str, expected: str
) -> None:
    assert str(parse_marker(marker1).intersect(parse_marker(marker2))) == expected


def test_single_marker_union() -> None:
    m = parse_marker('sys_platform == "darwin"')

    union = m.union(parse_marker('implementation_name == "cpython"'))
    assert str(union) == 'sys_platform == "darwin" or implementation_name == "cpython"'


def test_single_marker_union_is_any() -> None:
    m = parse_marker('python_version >= "3.4"')

    union = m.union(parse_marker('python_version < "3.6"'))
    assert union.is_any()


@pytest.mark.parametrize(
    ("marker1", "marker2", "expected"),
    [
        (
            'python_version < "3.6"',
            'python_version < "3.4"',
            'python_version < "3.6"',
        ),
        (
            'sys_platform == "linux"',
            'sys_platform != "win32"',
            'sys_platform != "win32"',
        ),
        (
            'python_version == "3.6"',
            'python_version > "3.6"',
            'python_version >= "3.6"',
        ),
        (
            'python_version == "3.6"',
            'python_version < "3.6"',
            'python_version <= "3.6"',
        ),
        (
            'python_version < "3.6"',
            'python_version > "3.6"',
            'python_version != "3.6"',
        ),
        (
            'python_version == "3.6"',
            'python_version >= "3.7"',
            'python_version >= "3.6"',
        ),
        (
            'python_version <= "3.6"',
            'python_version >= "3.7"',
            "",
        ),
    ],
)
def test_single_marker_union_is_single_marker(
    marker1: str, marker2: str, expected: str
) -> None:
    m = parse_marker(marker1)

    union = m.union(parse_marker(marker2))
    assert str(union) == expected


def test_single_marker_union_with_multi() -> None:
    m = parse_marker('sys_platform == "darwin"')

    union = m.union(
        parse_marker('implementation_name == "cpython" and python_version >= "3.6"')
    )
    assert (
        str(union) == 'implementation_name == "cpython" and python_version >= "3.6" or'
        ' sys_platform == "darwin"'
    )


def test_single_marker_union_with_multi_duplicate() -> None:
    m = parse_marker('sys_platform == "darwin" and python_version >= "3.6"')

    union = m.union(
        parse_marker('sys_platform == "darwin" and python_version >= "3.6"')
    )
    assert str(union) == 'sys_platform == "darwin" and python_version >= "3.6"'


@pytest.mark.parametrize(
    ("single_marker", "multi_marker", "expected"),
    [
        (
            'python_version >= "3.6"',
            'python_version >= "3.7" and sys_platform == "win32"',
            'python_version >= "3.6"',
        ),
        (
            'sys_platform == "linux"',
            'sys_platform != "linux" and sys_platform != "win32"',
            'sys_platform != "win32"',
        ),
    ],
)
def test_single_marker_union_with_multi_is_single_marker(
    single_marker: str, multi_marker: str, expected: str
) -> None:
    m1 = parse_marker(single_marker)
    m2 = parse_marker(multi_marker)
    assert str(m1.union(m2)) == expected
    assert str(m2.union(m1)) == expected


def test_single_marker_union_with_multi_cannot_be_simplified() -> None:
    m = parse_marker('python_version >= "3.7"')
    union = m.union(parse_marker('python_version >= "3.6" and sys_platform == "win32"'))
    assert (
        str(union)
        == 'python_version >= "3.6" and sys_platform == "win32" or python_version >='
        ' "3.7"'
    )


def test_single_marker_union_with_multi_is_union_of_single_markers() -> None:
    m = parse_marker('python_version >= "3.6"')
    union = m.union(parse_marker('python_version < "3.6" and sys_platform == "win32"'))
    assert str(union) == 'sys_platform == "win32" or python_version >= "3.6"'


def test_single_marker_union_with_multi_union_is_union_of_single_markers() -> None:
    m = parse_marker('python_version >= "3.6"')
    union = m.union(
        parse_marker(
            'python_version < "3.6" and sys_platform == "win32" or python_version <'
            ' "3.6" and sys_platform == "linux"'
        )
    )
    assert (
        str(union)
        == 'sys_platform == "win32" or sys_platform == "linux" or python_version >='
        ' "3.6"'
    )


def test_single_marker_union_with_union() -> None:
    m = parse_marker('sys_platform == "darwin"')

    union = m.union(
        parse_marker('implementation_name == "cpython" or python_version >= "3.6"')
    )
    assert (
        str(union)
        == 'implementation_name == "cpython" or python_version >= "3.6" or sys_platform'
        ' == "darwin"'
    )


def test_single_marker_not_in_python_union() -> None:
    m = parse_marker('python_version not in "2.7, 3.0, 3.1"')

    union = m.union(parse_marker('python_version not in "2.7, 3.0, 3.1, 3.2"'))
    assert str(union) == 'python_version not in "2.7, 3.0, 3.1"'


def test_single_marker_union_with_union_duplicate() -> None:
    m = parse_marker('sys_platform == "darwin"')

    union = m.union(parse_marker('sys_platform == "darwin" or python_version >= "3.6"'))
    assert str(union) == 'sys_platform == "darwin" or python_version >= "3.6"'

    m = parse_marker('python_version >= "3.7"')

    union = m.union(parse_marker('sys_platform == "darwin" or python_version >= "3.6"'))
    assert str(union) == 'sys_platform == "darwin" or python_version >= "3.6"'

    m = parse_marker('python_version <= "3.6"')

    union = m.union(parse_marker('sys_platform == "darwin" or python_version < "3.4"'))
    assert str(union) == 'sys_platform == "darwin" or python_version <= "3.6"'


def test_single_marker_union_with_inverse() -> None:
    m = parse_marker('sys_platform == "darwin"')
    union = m.union(parse_marker('sys_platform != "darwin"'))
    assert union.is_any()


@pytest.mark.parametrize(
    ("marker1", "marker2", "expected"),
    [
        # same value
        ('extra == "a"', 'extra == "a"', 'extra == "a"'),
        ('extra == "a"', 'extra != "a"', ""),
        ('extra != "a"', 'extra == "a"', ""),
        ('extra != "a"', 'extra != "a"', 'extra != "a"'),
        # different values
        ('extra == "a"', 'extra == "b"', 'extra == "a" or extra == "b"'),
        ('extra == "a"', 'extra != "b"', 'extra == "a" or extra != "b"'),
        ('extra != "a"', 'extra == "b"', 'extra != "a" or extra == "b"'),
        ('extra != "a"', 'extra != "b"', 'extra != "a" or extra != "b"'),
        # AtomicMultiMarker
        (
            'extra == "a" and extra == "b"',
            'extra == "c"',
            'extra == "a" and extra == "b" or extra == "c"',
        ),
        (
            'extra != "a" and extra != "b"',
            'extra != "c"',
            'extra != "a" and extra != "b" or extra != "c"',
        ),
        (
            'extra != "a" and extra != "b"',
            'extra == "c"',
            'extra != "a" and extra != "b" or extra == "c"',
        ),
        (
            'extra == "a" and extra == "b"',
            'extra != "c"',
            'extra == "a" and extra == "b" or extra != "c"',
        ),
        (
            'extra == "a" and extra == "b"',
            'extra == "a" and extra == "b"',
            'extra == "a" and extra == "b"',
        ),
        (
            'extra == "a" and extra == "b"',
            'extra == "a" and extra == "b" and extra == "c"',
            'extra == "a" and extra == "b"',
        ),
        (
            'extra == "a" and extra == "b" and extra == "c" and extra == "d"',
            'extra == "a" and extra == "b"',
            'extra == "a" and extra == "b"',
        ),
        (
            'extra == "a" and extra == "b"',
            'extra == "c" and extra != "d"',
            'extra == "a" and extra == "b" or extra == "c" and extra != "d"',
        ),
        (
            'extra != "a" and extra != "b"',
            'extra == "a"',
            'extra != "b" or extra == "a"',
        ),
        (
            'extra != "a" and extra == "b"',
            'extra == "a" and extra == "c"',
            'extra != "a" and extra == "b" or extra == "a" and extra == "c"',
        ),
        (
            'extra != "a" and extra != "b"',
            'extra != "a"',
            'extra != "a"',
        ),
        (
            'extra == "a" and extra != "b"',
            'extra == "a"',
            'extra == "a"',
        ),
        # AtomicMarkerUnion
        (
            'extra == "a" or extra == "b"',
            'extra == "c"',
            'extra == "a" or extra == "b" or extra == "c"',
        ),
        (
            'extra == "a" or extra == "b"',
            'extra != "c"',
            'extra == "a" or extra == "b" or extra != "c"',
        ),
        (
            'extra == "a" or extra == "b"',
            'extra == "a"',
            'extra == "a" or extra == "b"',
        ),
        (
            'extra != "a" or extra == "b"',
            'extra != "a"',
            'extra != "a" or extra == "b"',
        ),
        (
            'extra == "a" or extra == "b"',
            'extra != "a"',
            "",
        ),
        (
            'extra == "a" or extra == "b"',
            'extra == "a" or extra == "b"',
            'extra == "a" or extra == "b"',
        ),
        (
            'extra == "a" or extra == "b"',
            'extra == "a" or extra == "b" or extra == "c"',
            'extra == "a" or extra == "b" or extra == "c"',
        ),
        (
            'extra == "a" or extra == "b" or extra == "c" or extra == "d"',
            'extra == "a" or extra == "b"',
            'extra == "a" or extra == "b" or extra == "c" or extra == "d"',
        ),
        (
            'extra == "a" or extra == "b"',
            'extra == "a" or extra != "c"',
            'extra == "a" or extra == "b" or extra != "c"',
        ),
        # AtomicMultiMarker and AtomicMarkerUnion
        (
            'extra != "a" and extra != "b"',
            'extra == "a" or extra == "b"',
            "",
        ),
        (
            'extra != "a" and extra != "b"',
            'extra == "a" or extra == "c"',
            'extra == "a" or extra == "c" or extra != "b"',
        ),
        (
            'extra != "a" and extra != "b"',
            'extra == "c" or extra == "d"',
            'extra != "a" and extra != "b" or extra == "c" or extra == "d"',
        ),
        (
            'extra == "a" or extra == "b"',
            'extra == "a" and extra == "c"',
            'extra == "a" or extra == "b"',
        ),
        (
            'extra == "a" and extra == "c"',
            'extra == "a" or extra == "b"',
            'extra == "a" or extra == "b"',
        ),
    ],
)
def test_single_marker_union_extras(marker1: str, marker2: str, expected: str) -> None:
    assert str(parse_marker(marker1).union(parse_marker(marker2))) == expected


def test_multi_marker() -> None:
    m = parse_marker('sys_platform == "darwin" and implementation_name == "cpython"')

    assert isinstance(m, MultiMarker)
    assert m.markers == (
        parse_marker('sys_platform == "darwin"'),
        parse_marker('implementation_name == "cpython"'),
    )


def test_multi_marker_is_empty_is_contradictory() -> None:
    m = parse_marker(
        'sys_platform == "linux" and python_version >= "3.5" and python_version < "2.8"'
    )

    assert m.is_empty()

    m = parse_marker('sys_platform == "linux" and sys_platform == "win32"')

    assert m.is_empty()


def test_multi_complex_multi_marker_is_empty() -> None:
    m1 = parse_marker(
        'python_full_version >= "3.0.0" and python_full_version < "3.4.0"'
    )
    m2 = parse_marker(
        'python_version >= "3.6" and python_full_version < "3.0.0" and python_version <'
        ' "3.7"'
    )
    m3 = parse_marker(
        'python_version >= "3.6" and python_version < "3.7" and python_full_version >='
        ' "3.5.0"'
    )

    m = m1.intersect(m2.union(m3))

    assert m.is_empty()


def test_multi_marker_is_any() -> None:
    m1 = parse_marker('python_version != "3.6" or python_version == "3.6"')
    m2 = parse_marker('python_version != "3.7" or python_version == "3.7"')

    assert m1.intersect(m2).is_any()
    assert m2.intersect(m1).is_any()


def test_multi_marker_intersect_multi() -> None:
    m = parse_marker('sys_platform == "darwin" and implementation_name == "cpython"')

    intersection = m.intersect(
        parse_marker('python_version >= "3.6" and os_name == "Windows"')
    )
    assert (
        str(intersection)
        == 'sys_platform == "darwin" and implementation_name == "cpython" '
        'and python_version >= "3.6" and os_name == "Windows"'
    )


def test_multi_marker_intersect_multi_with_overlapping_constraints() -> None:
    m = parse_marker('sys_platform == "darwin" and python_version < "3.6"')

    intersection = m.intersect(
        parse_marker(
            'python_version <= "3.4" and os_name == "Windows" and sys_platform =='
            ' "darwin"'
        )
    )
    assert (
        str(intersection)
        == 'sys_platform == "darwin" and python_version <= "3.4" and os_name =='
        ' "Windows"'
    )


def test_multi_marker_intersect_with_union_drops_union() -> None:
    m = parse_marker('python_version >= "3" and python_version < "4"')
    m2 = parse_marker('python_version < "2" or python_version >= "3"')
    assert str(m.intersect(m2)) == str(m)
    assert str(m2.intersect(m)) == str(m)


def test_multi_marker_intersect_with_multi_union_leads_to_empty_in_one_step() -> None:
    # empty marker in one step
    # py == 2 and (py < 2 or py >= 3) -> empty
    m = parse_marker('sys_platform == "darwin" and python_version == "2"')
    m2 = parse_marker(
        'sys_platform == "darwin" and (python_version < "2" or python_version >= "3")'
    )
    assert m.intersect(m2).is_empty()
    assert m2.intersect(m).is_empty()


def test_multi_marker_intersect_with_multi_union_leads_to_empty_in_two_steps() -> None:
    # empty marker in two steps
    # py >= 2 and (py < 2 or py >= 3) -> py >= 3
    # py < 3 and py >= 3 -> empty
    m = parse_marker('python_version >= "2" and python_version < "3"')
    m2 = parse_marker(
        'sys_platform == "darwin" and (python_version < "2" or python_version >= "3")'
    )
    assert m.intersect(m2).is_empty()
    assert m2.intersect(m).is_empty()


def test_multi_marker_union_multi() -> None:
    m = parse_marker('sys_platform == "darwin" and implementation_name == "cpython"')

    union = m.union(parse_marker('python_version >= "3.6" and os_name == "Windows"'))
    assert (
        str(union) == 'sys_platform == "darwin" and implementation_name == "cpython" '
        'or python_version >= "3.6" and os_name == "Windows"'
    )


def test_multi_marker_union_multi_is_single_marker() -> None:
    m = parse_marker('python_version >= "3" and sys_platform == "win32"')
    m2 = parse_marker('sys_platform != "win32" and python_version >= "3"')
    assert str(m.union(m2)) == 'python_version >= "3"'
    assert str(m2.union(m)) == 'python_version >= "3"'


@pytest.mark.parametrize(
    "marker1, marker2, expected",
    [
        (
            'python_version >= "3" and sys_platform == "win32"',
            (
                'python_version >= "3" and sys_platform != "win32" and sys_platform !='
                ' "linux"'
            ),
            'python_version >= "3" and sys_platform != "linux"',
        ),
        (
            (
                'python_version >= "3.8" and python_version < "4.0" and sys_platform =='
                ' "win32"'
            ),
            'python_version >= "3.8" and python_version < "4.0"',
            'python_version >= "3.8" and python_version < "4.0"',
        ),
    ],
)
def test_multi_marker_union_multi_is_multi(
    marker1: str, marker2: str, expected: str
) -> None:
    m1 = parse_marker(marker1)
    m2 = parse_marker(marker2)
    assert str(m1.union(m2)) == expected
    assert str(m2.union(m1)) == expected


@pytest.mark.parametrize(
    "marker1, marker2, expected",
    [
        # Equivalent ranges
        (
            'python_version == "3.8" or python_version == "3.9"',
            'python_version >= "3.8" and python_version <= "3.9"',
            'python_version >= "3.8" and python_version < "3.10"',
        ),
        (
            'python_version == "3.8" or python_version == "3.9"',
            (
                'python_version >= "3.8" and python_version <= "3.9"'
                ' and sys_platform == "linux"'
            ),
            'python_version >= "3.8" and python_version < "3.10"',
        ),
        (
            'python_version == "3.8" or python_version == "3.9"',
            (
                'python_version >= "3.8" and python_version < "3.10"'
                ' and sys_platform == "linux"'
            ),
            'python_version >= "3.8" and python_version < "3.10"',
        ),
        (
            'python_version == "3.8" or python_version == "3.9"',
            (
                'python_version > "3.7" and python_version < "3.10"'
                ' and sys_platform == "linux"'
            ),
            'python_version > "3.7" and python_version < "3.10"',
        ),
        (
            'python_version == "3.8" or python_version == "3.9"',
            (
                'python_version > "3.7" and python_version <= "3.9"'
                ' and sys_platform == "linux"'
            ),
            'python_version > "3.7" and python_version < "3.10"',
        ),
        (
            (
                'python_version == "3.8" or python_version == "3.9"'
                ' or python_version == "3.10"'
            ),
            (
                'python_version >= "3.8" and python_version <= "3.10"'
                ' and sys_platform == "linux"'
            ),
            'python_version >= "3.8" and python_version <= "3.10"',
        ),
        (
            (
                'python_version == "3.8" or python_version == "3.9"'
                ' or python_version == "3.10"'
            ),
            (
                'python_version >= "3.8" and python_version < "3.11"'
                ' and sys_platform == "linux"'
            ),
            'python_version >= "3.8" and python_version < "3.11"',
        ),
        (
            (
                'python_version == "3.8" or python_version == "3.9"'
                ' or python_version == "3.10"'
            ),
            (
                'python_version > "3.7" and python_version <= "3.10"'
                ' and sys_platform == "linux"'
            ),
            'python_version > "3.7" and python_version <= "3.10"',
        ),
        (
            (
                'python_version == "3.8" or python_version == "3.9"'
                ' or python_version == "3.10"'
            ),
            (
                'python_version > "3.7" and python_version < "3.11"'
                ' and sys_platform == "linux"'
            ),
            'python_version > "3.7" and python_version < "3.11"',
        ),
        # Ranges with same start
        (
            'python_version >= "3.6" and python_full_version < "3.6.2"',
            'python_version >= "3.6" and python_version < "3.7"',
            'python_version == "3.6"',
        ),
        (
            'python_version >= "3.6" and python_full_version < "3.7.2"',
            'python_version >= "3.6" and python_version < "3.8"',
            'python_version >= "3.6" and python_version < "3.8"',
        ),
        (
            'python_version > "3.6" and python_full_version < "3.7.2"',
            'python_version > "3.6" and python_version < "3.8"',
            'python_version > "3.6" and python_version < "3.8"',
        ),
        (
            'python_version > "3.7"',
            'python_version >= "3.8" and sys_platform == "linux"',
            'python_version > "3.7"',
        ),
        # Ranges meet exactly (adjacent ranges)
        (
            'python_version >= "3.6" and python_full_version < "3.6.2"',
            'python_full_version >= "3.6.2" and python_version < "3.7"',
            'python_version == "3.6"',
        ),
        (
            'python_version >= "3.6" and python_full_version < "3.7.2"',
            'python_full_version >= "3.6.2" and python_version < "3.8"',
            'python_version >= "3.6" and python_version < "3.8"',
        ),
        (
            'python_version >= "3.6" and python_full_version <= "3.6.2"',
            'python_full_version > "3.6.2" and python_version < "3.7"',
            'python_version == "3.6"',
        ),
        (
            'python_version >= "3.6" and python_full_version <= "3.7.2"',
            'python_full_version > "3.6.2" and python_version < "3.8"',
            'python_version >= "3.6" and python_version < "3.8"',
        ),
        (
            'python_version >= "3.8" and python_version < "3.9"',
            'python_version >= "3.9" and python_version < "3.11"',
            'python_version >= "3.8" and python_version < "3.11"',
        ),
        (
            'python_version >= "3.8" and python_version < "3.9"',
            'python_version >= "3.9" and python_version < "3.10"',
            'python_version >= "3.8" and python_version < "3.10"',
        ),
        (
            'python_version == "3.8"',
            'python_version == "3.9"',
            'python_version >= "3.8" and python_version < "3.10"',
        ),
        # Ranges overlap
        (
            'python_version >= "3.6" and python_full_version <= "3.6.8"',
            'python_full_version >= "3.6.2" and python_version < "3.7"',
            'python_version == "3.6"',
        ),
        (
            'python_version >= "3.6" and python_full_version <= "3.7.8"',
            'python_full_version >= "3.6.2" and python_version < "3.8"',
            'python_version >= "3.6" and python_version < "3.8"',
        ),
        # Ranges with same end.
        (
            'python_version >= "3.6" and python_version < "3.7"',
            'python_full_version >= "3.6.2" and python_version < "3.7"',
            'python_version == "3.6"',
        ),
        (
            'python_version >= "3.6" and python_version < "3.8"',
            'python_full_version >= "3.6.2" and python_version < "3.8"',
            'python_version >= "3.6" and python_version < "3.8"',
        ),
        (
            'python_version >= "3.6" and python_version <= "3.7"',
            'python_full_version >= "3.6.2" and python_version <= "3.7"',
            'python_version >= "3.6" and python_version <= "3.7"',
        ),
        # A range covers an exact marker.
        (
            'python_version >= "3.6" and python_version <= "3.7"',
            'python_version == "3.6"',
            'python_version >= "3.6" and python_version <= "3.7"',
        ),
        (
            'python_version >= "3.6" and python_version <= "3.7"',
            'python_version == "3.6" and implementation_name == "cpython"',
            'python_version >= "3.6" and python_version <= "3.7"',
        ),
        (
            'python_version >= "3.6" and python_version <= "3.7"',
            'python_full_version == "3.6.2"',
            'python_version >= "3.6" and python_version <= "3.7"',
        ),
        (
            'python_version >= "3.6" and python_version <= "3.7"',
            'python_full_version == "3.6.2" and implementation_name == "cpython"',
            'python_version >= "3.6" and python_version <= "3.7"',
        ),
        (
            'python_version >= "3.6" and python_version <= "3.7"',
            'python_version == "3.7"',
            'python_version >= "3.6" and python_version <= "3.7"',
        ),
        (
            'python_version >= "3.6" and python_version <= "3.7"',
            'python_version == "3.7" and implementation_name == "cpython"',
            'python_version >= "3.6" and python_version <= "3.7"',
        ),
        # complex
        (
            'python_version == "3.10" and platform_system == "Linux"',
            (
                'python_version == "3.11" and platform_system != "Darwin"'
                ' or platform_system != "Linux" and platform_system != "Darwin"'
                ' and python_version <= "3.11" and python_full_version >= "3.10.0"'
            ),
            (
                'python_version >= "3.10" and python_version <= "3.11"'
                ' and platform_system != "Darwin"'
            ),
        ),
        (
            (
                'python_version == "3.6" and platform_system == "Linux"'
                ' and platform_machine == "aarch64" or python_version == "3.9"'
                ' and platform_system != "Darwin" or python_version == "3.9"'
                ' and platform_machine != "arm64" or python_version >= "3.8"'
                ' and platform_system == "Linux" and platform_machine == "aarch64"'
                ' and python_version < "3.10"'
            ),
            (
                'python_version == "3.7" and platform_system == "Linux"'
                ' and platform_machine == "aarch64"'
            ),
            (
                'python_version >= "3.6" and python_version < "3.10"'
                ' and platform_system == "Linux" and platform_machine == "aarch64"'
                ' or python_version == "3.9" and platform_system != "Darwin"'
                ' or python_version == "3.9" and platform_machine != "arm64"'
            ),
        ),
    ],
)
def test_version_ranges_collapse_on_union(
    marker1: str, marker2: str, expected: str
) -> None:
    m1 = parse_marker(marker1)
    m2 = parse_marker(marker2)
    assert str(m1.union(m2)) == expected
    assert str(m2.union(m1)) == expected


def test_multi_marker_union_with_union() -> None:
    m1 = parse_marker('sys_platform == "darwin" and implementation_name == "cpython"')
    m2 = parse_marker('python_version >= "3.6" or os_name == "Windows"')

    # Union isn't _quite_ symmetrical.
    expected1 = (
        'sys_platform == "darwin" and implementation_name == "cpython" or'
        ' python_version >= "3.6" or os_name == "Windows"'
    )
    assert str(m1.union(m2)) == expected1

    expected2 = (
        'python_version >= "3.6" or os_name == "Windows" or'
        ' sys_platform == "darwin" and implementation_name == "cpython"'
    )
    assert str(m2.union(m1)) == expected2


def test_multi_marker_union_with_multi_union_is_single_marker() -> None:
    m = parse_marker('sys_platform == "darwin" and python_version == "3"')
    m2 = parse_marker(
        'sys_platform == "darwin" and python_version < "3" or sys_platform == "darwin"'
        ' and python_version > "3"'
    )
    assert str(m.union(m2)) == 'sys_platform == "darwin"'
    assert str(m2.union(m)) == 'sys_platform == "darwin"'


def test_multi_marker_union_with_union_multi_is_single_marker() -> None:
    m = parse_marker('sys_platform == "darwin" and python_version == "3"')
    m2 = parse_marker(
        'sys_platform == "darwin" and (python_version < "3" or python_version > "3")'
    )
    assert str(m.union(m2)) == 'sys_platform == "darwin"'
    assert str(m2.union(m)) == 'sys_platform == "darwin"'


def test_marker_union() -> None:
    m = parse_marker('sys_platform == "darwin" or implementation_name == "cpython"')

    assert isinstance(m, MarkerUnion)
    assert m.markers == (
        parse_marker('sys_platform == "darwin"'),
        parse_marker('implementation_name == "cpython"'),
    )


def test_marker_union_deduplicate() -> None:
    m = parse_marker(
        'sys_platform == "darwin" or implementation_name == "cpython" or sys_platform'
        ' == "darwin"'
    )

    assert str(m) == 'sys_platform == "darwin" or implementation_name == "cpython"'


def test_marker_union_intersect_single_marker() -> None:
    m = parse_marker('sys_platform == "darwin" or python_version < "3.4"')

    intersection = m.intersect(parse_marker('implementation_name == "cpython"'))
    assert (
        str(intersection) == '(sys_platform == "darwin" or python_version < "3.4")'
        ' and implementation_name == "cpython"'
    )


def test_marker_union_intersect_single_with_overlapping_constraints() -> None:
    m = parse_marker('sys_platform == "darwin" or python_version < "3.4"')

    intersection = m.intersect(parse_marker('python_version <= "3.6"'))
    assert (
        str(intersection)
        == 'sys_platform == "darwin" and python_version <= "3.6" or python_version <'
        ' "3.4"'
    )

    m = parse_marker('sys_platform == "darwin" or python_version < "3.4"')
    intersection = m.intersect(parse_marker('sys_platform == "darwin"'))
    assert str(intersection) == 'sys_platform == "darwin"'


def test_marker_union_intersect_marker_union() -> None:
    m = parse_marker('sys_platform == "darwin" or python_version < "3.4"')

    intersection = m.intersect(
        parse_marker('implementation_name == "cpython" or os_name == "Windows"')
    )
    assert (
        str(intersection) == '(sys_platform == "darwin" or python_version < "3.4") and '
        '(implementation_name == "cpython" or os_name == "Windows")'
    )


def test_marker_union_intersect_marker_union_drops_unnecessary_markers() -> None:
    m = parse_marker(
        'python_version >= "2.7" and python_version < "2.8" '
        'or python_version >= "3.4" and python_version < "4.0"'
    )
    m2 = parse_marker(
        'python_version >= "2.7" and python_version < "2.8" '
        'or python_version >= "3.4" and python_version < "4.0"'
    )

    intersection = m.intersect(m2)
    expected = (
        'python_version == "2.7" or python_version >= "3.4" and python_version < "4.0"'
    )
    assert str(intersection) == expected


def test_marker_union_intersect_multi_marker() -> None:
    m1 = parse_marker('sys_platform == "darwin" or python_version < "3.4"')
    m2 = parse_marker('implementation_name == "cpython" and os_name == "Windows"')

    # Intersection isn't _quite_ symmetrical.
    expected1 = (
        '(sys_platform == "darwin" or python_version < "3.4")'
        ' and implementation_name == "cpython" and os_name == "Windows"'
    )

    intersection = m1.intersect(m2)
    assert str(intersection) == expected1

    expected2 = (
        'implementation_name == "cpython" and os_name == "Windows"'
        ' and (sys_platform == "darwin" or python_version < "3.4")'
    )

    intersection = m2.intersect(m1)
    assert str(intersection) == expected2


def test_marker_union_union_with_union() -> None:
    m = parse_marker('sys_platform == "darwin" or python_version < "3.4"')

    union = m.union(
        parse_marker('implementation_name == "cpython" or os_name == "Windows"')
    )
    assert (
        str(union) == 'sys_platform == "darwin" or python_version < "3.4" '
        'or implementation_name == "cpython" or os_name == "Windows"'
    )


def test_marker_union_union_duplicates() -> None:
    m = parse_marker('sys_platform == "darwin" or python_version < "3.4"')

    union = m.union(parse_marker('sys_platform == "darwin" or os_name == "Windows"'))
    assert (
        str(union)
        == 'sys_platform == "darwin" or python_version < "3.4" or os_name == "Windows"'
    )

    m = parse_marker('sys_platform == "darwin" or python_version < "3.4"')

    union = m.union(
        parse_marker(
            'sys_platform == "darwin" or os_name == "Windows" or python_version <='
            ' "3.6"'
        )
    )
    assert (
        str(union)
        == 'sys_platform == "darwin" or python_version <= "3.6" or os_name == "Windows"'
    )


def test_marker_union_all_any() -> None:
    union = MarkerUnion.of(parse_marker(""), parse_marker(""))

    assert union.is_any()


def test_marker_union_not_all_any() -> None:
    union = MarkerUnion.of(parse_marker(""), parse_marker(""), parse_marker(EMPTY))

    assert union.is_any()


def test_marker_union_all_empty() -> None:
    union = MarkerUnion.of(parse_marker(EMPTY), parse_marker(EMPTY))

    assert union.is_empty()


def test_marker_union_not_all_empty() -> None:
    union = MarkerUnion.of(parse_marker(EMPTY), parse_marker(EMPTY), parse_marker(""))

    assert not union.is_empty()


# Normalizing these markers makes them more complex, so union() and intersection()
# return the unnormalized form, which must not keep the empty or any marker.
UNNORMALIZED_UNION = (
    'python_version < "3.9" and sys_platform == "win32"'
    ' or python_version >= "3.9" and platform_machine == "aarch64"'
)
UNNORMALIZED_MULTI = (
    '(python_version < "3.9" or sys_platform == "win32")'
    ' and (python_version >= "3.9" or platform_machine == "aarch64")'
)


@pytest.mark.parametrize("marker", [UNNORMALIZED_UNION, UNNORMALIZED_MULTI])
def test_union_with_empty_marker(marker: str) -> None:
    m = parse_marker(marker)

    assert str(m.union(EmptyMarker())) == marker
    assert str(EmptyMarker().union(m)) == marker
    assert str(union(m, EmptyMarker())) == marker


@pytest.mark.parametrize("marker", [UNNORMALIZED_UNION, UNNORMALIZED_MULTI])
def test_intersection_with_any_marker(marker: str) -> None:
    m = parse_marker(marker)

    assert str(m.intersect(AnyMarker())) == marker
    assert str(AnyMarker().intersect(m)) == marker
    assert str(intersection(m, AnyMarker())) == marker


def test_union_and_intersection_of_identity_markers() -> None:
    assert union(EmptyMarker(), EmptyMarker()).is_empty()
    assert intersection(AnyMarker(), AnyMarker()).is_any()


def test_intersect_compacts_constraints() -> None:
    m = parse_marker('python_version < "4.0"')

    intersection = m.intersect(parse_marker('python_version < "5.0"'))
    assert str(intersection) == 'python_version < "4.0"'


def test_multi_marker_removes_duplicates() -> None:
    m = parse_marker('sys_platform == "win32" and sys_platform == "win32"')

    assert str(m) == 'sys_platform == "win32"'

    m = parse_marker(
        'sys_platform == "darwin" and implementation_name == "cpython" '
        'and sys_platform == "darwin" and implementation_name == "cpython"'
    )

    assert str(m) == 'sys_platform == "darwin" and implementation_name == "cpython"'


@pytest.mark.parametrize(
    ("marker_string", "environment", "expected"),
    [
        (f"os_name == '{os.name}'", None, True),
        ("os_name == 'foo'", {"os_name": "foo"}, True),
        ("os_name == 'foo'", {"os_name": "bar"}, False),
        ("'2.7' in python_version", {"python_version": "2.7.5"}, True),
        ("'2.7' not in python_version", {"python_version": "2.7"}, False),
        (
            "os_name == 'foo' and python_version ~= '2.7.0'",
            {"os_name": "foo", "python_version": "2.7.6"},
            True,
        ),
        (
            "python_version ~= '2.7.0' and (os_name == 'foo' or os_name == 'bar')",
            {"os_name": "foo", "python_version": "2.7.4"},
            True,
        ),
        (
            "python_version ~= '2.7.0' and (os_name == 'foo' or os_name == 'bar')",
            {"os_name": "bar", "python_version": "2.7.4"},
            True,
        ),
        (
            "python_version ~= '2.7.0' and (os_name == 'foo' or os_name == 'bar')",
            {"os_name": "other", "python_version": "2.7.4"},
            False,
        ),
        (f"os.name == '{os.name}'", None, True),
        ("sys.platform == 'win32'", {"sys_platform": "linux2"}, False),
        ("platform.version in 'Ubuntu'", {"platform_version": "#39"}, False),
        ("platform.machine=='x86_64'", {"platform_machine": "x86_64"}, True),
        (
            "platform.python_implementation=='Jython'",
            {"platform_python_implementation": "CPython"},
            False,
        ),
        (
            "python_version == '2.5' and platform.python_implementation!= 'Jython'",
            {"python_version": "2.7"},
            False,
        ),
        (
            (
                "platform_machine in 'x86_64 X86_64 aarch64 AARCH64 ppc64le PPC64LE"
                " amd64 AMD64 win32 WIN32'"
            ),
            {"platform_machine": "foo"},
            False,
        ),
        (
            (
                "platform_machine in 'x86_64 X86_64 aarch64 AARCH64 ppc64le PPC64LE"
                " amd64 AMD64 win32 WIN32'"
            ),
            {"platform_machine": "x86_64"},
            True,
        ),
        (
            (
                "platform_machine not in 'x86_64 X86_64 aarch64 AARCH64 ppc64le PPC64LE"
                " amd64 AMD64 win32 WIN32'"
            ),
            {"platform_machine": "foo"},
            True,
        ),
        (
            (
                "platform_machine not in 'x86_64 X86_64 aarch64 AARCH64 ppc64le PPC64LE"
                " amd64 AMD64 win32 WIN32'"
            ),
            {"platform_machine": "x86_64"},
            False,
        ),
        ('"tegra" in platform_release', {"platform_release": "5.10.120-tegra"}, True),
        ('"tegra" in platform_release', {"platform_release": "5.10.120"}, False),
        (
            '"tegra" not in platform_release',
            {"platform_release": "5.10.120-tegra"},
            False,
        ),
        ('"tegra" not in platform_release', {"platform_release": "5.10.120"}, True),
        (
            "platform_machine == 'aarch64' and 'tegra' in platform_release",
            {"platform_release": "5.10.120-tegra", "platform_machine": "aarch64"},
            True,
        ),
        (
            "platform_release != '4.9.253-tegra'",
            {"platform_release": "4.9.254-tegra"},
            True,
        ),
        (
            "platform_release != '4.9.253-tegra'",
            {"platform_release": "4.9.253"},
            True,
        ),
        # both terms must be kept, not just the "not in" one
        ("os_name != 'a' and 'b' not in os_name", {"os_name": "a"}, False),
        ("os_name != 'a' and 'b' not in os_name", {"os_name": "ab"}, False),
        ("os_name != 'a' and 'b' not in os_name", {"os_name": "c"}, True),
        (
            "platform_release >= '6.6.0+rpt-rpi-v8'",
            {"platform_release": "6.6.20+rpt-rpi-v8"},
            True,
        ),
        (
            "platform_release < '5.10.123-tegra' and platform_release >= '4.9.254-tegra'",
            {"platform_release": "4.9.254-tegra"},
            True,
        ),
        # extras
        # single extra
        ("extra == 'security'", {"extra": "quux"}, False),
        ("extra == 'security'", {"extra": "security"}, True),
        ("extra != 'security'", {"extra": "quux"}, True),
        ("extra != 'security'", {"extra": "security"}, False),
        # normalization
        ("extra == 'Security.1'", {"extra": "security-1"}, True),
        # extra unknown
        ("extra == 'a'", {}, True),
        ("extra != 'a'", {}, True),
        ("extra == 'a' and extra == 'b'", {}, True),
        # extra explicitly not set
        ("extra == 'a'", {"extra": ()}, False),
        ("extra != 'b'", {"extra": ()}, True),
        ("extra == 'a' and extra == 'b'", {"extra": ()}, False),
        ("extra == 'a' or extra == 'b'", {"extra": ()}, False),
        ("extra != 'a' and extra != 'b'", {"extra": ()}, True),
        ("extra != 'a' or extra != 'b'", {"extra": ()}, True),
        ("extra != 'a' and extra == 'b'", {"extra": ()}, False),
        ("extra != 'a' or extra == 'b'", {"extra": ()}, True),
        # multiple extras
        ("extra == 'a'", {"extra": ("a", "b")}, True),
        ("extra == 'a'", {"extra": ("b", "c")}, False),
        ("extra != 'a'", {"extra": ("a", "b")}, False),
        ("extra != 'a'", {"extra": ("b", "c")}, True),
        ("extra == 'a' and extra == 'b'", {"extra": ("a", "b", "c")}, True),
        ("extra == 'a' and extra == 'b'", {"extra": ("a", "c")}, False),
        ("extra == 'a' or extra == 'b'", {"extra": ("a", "c")}, True),
        ("extra == 'a' or extra == 'b'", {"extra": ("b", "c")}, True),
        ("extra == 'a' or extra == 'b'", {"extra": ("c", "d")}, False),
        ("extra != 'a' and extra != 'b'", {"extra": ("a", "c")}, False),
        ("extra != 'a' and extra != 'b'", {"extra": ("b", "c")}, False),
        ("extra != 'a' and extra != 'b'", {"extra": ("c", "d")}, True),
        ("extra != 'a' or extra != 'b'", {"extra": ("a", "b", "c")}, False),
        ("extra != 'a' or extra != 'b'", {"extra": ("a", "c")}, True),
        ("extra != 'a' or extra != 'b'", {"extra": ("b", "c")}, True),
        ("extra != 'a' and extra == 'b'", {"extra": ("a", "b")}, False),
        ("extra != 'a' and extra == 'b'", {"extra": ("b", "c")}, True),
        ("extra != 'a' and extra == 'b'", {"extra": ("c", "d")}, False),
        ("extra != 'a' or extra == 'b'", {"extra": ("a", "b")}, True),
        ("extra != 'a' or extra == 'b'", {"extra": ("c", "d")}, True),
        ("extra != 'a' or extra == 'b'", {"extra": ("a", "c")}, False),
        # extras starting with "in"
        ("extra == 'in1'", {"extra": ("in1",)}, True),
        ("extra == 'in1'", {"extra": ("other",)}, False),
        ("extra == 'in1' or extra == 'in2'", {"extra": ("in1",)}, True),
        ("extra == 'in1' or extra == 'in2'", {"extra": ("in2",)}, True),
        ("extra == 'in1' or extra == 'in2'", {"extra": ("in1", "in2")}, True),
        ("extra == 'in1' or extra == 'in2'", {"extra": ("other",)}, False),
        ("extra == 'in1' and extra == 'in2'", {"extra": ("in1",)}, False),
        ("extra == 'in1' and extra == 'in2'", {"extra": ("in2",)}, False),
        ("extra == 'in1' and extra == 'in2'", {"extra": ("in1", "in2")}, True),
        ("extra == 'in1' and extra == 'in2'", {"extra": ("other",)}, False),
    ],
)
def test_validate(
    marker_string: str, environment: dict[str, str] | None, expected: bool
) -> None:
    m = parse_marker(marker_string)

    assert m.validate(environment) is expected


@pytest.mark.parametrize(
    ("marker_string", "environment", "expected"),
    [
        # AnyMarker / EmptyMarker are returned unchanged.
        ("", {}, ""),
        ("", {"os_name": "linux"}, ""),
        (EMPTY, {}, EMPTY),
        (EMPTY, {"os_name": "linux"}, EMPTY),
        # Empty environment preserves the marker.
        ("os_name == 'foo'", {}, "os_name == 'foo'"),
        (
            "python_version >= '3.8' and sys_platform == 'linux'",
            {},
            "python_version >= '3.8' and sys_platform == 'linux'",
        ),
        # SingleMarker with name in env collapses to Any/Empty.
        ("os_name == 'foo'", {"os_name": "foo"}, ""),
        ("os_name == 'foo'", {"os_name": "bar"}, EMPTY),
        ("python_version >= '3.8'", {"python_version": "3.10"}, ""),
        ("python_version >= '3.8'", {"python_version": "3.7"}, EMPTY),
        # SingleMarker with name not in env is returned unchanged.
        ("os_name == 'foo'", {"sys_platform": "linux"}, "os_name == 'foo'"),
        # MultiMarker: only one name in env -> residual is the other branch.
        (
            "python_version >= '3.8' and sys_platform == 'linux'",
            {"python_version": "3.10"},
            "sys_platform == 'linux'",
        ),
        (
            "python_version >= '3.8' and sys_platform == 'linux'",
            {"sys_platform": "linux"},
            "python_version >= '3.8'",
        ),
        # MultiMarker: one branch is False -> whole thing collapses to Empty.
        (
            "python_version >= '3.8' and sys_platform == 'linux'",
            {"python_version": "3.7"},
            EMPTY,
        ),
        # MultiMarker: both names known.
        (
            "python_version >= '3.8' and sys_platform == 'linux'",
            {"python_version": "3.10", "sys_platform": "linux"},
            "",
        ),
        (
            "python_version >= '3.8' and sys_platform == 'linux'",
            {"python_version": "3.10", "sys_platform": "win32"},
            EMPTY,
        ),
        # MarkerUnion: one branch True -> collapses to Any.
        (
            "python_version >= '3.8' or sys_platform == 'linux'",
            {"python_version": "3.10"},
            "",
        ),
        # MarkerUnion: one branch False -> residual is the other branch.
        (
            "python_version >= '3.8' or sys_platform == 'linux'",
            {"python_version": "3.7"},
            "sys_platform == 'linux'",
        ),
        # MarkerUnion: both names known.
        (
            "python_version >= '3.8' or sys_platform == 'linux'",
            {"python_version": "3.7", "sys_platform": "win32"},
            EMPTY,
        ),
        # Nested: (A or B) and C, only python_version known.
        (
            "(python_version >= '3.8' or sys_platform == 'win32') and extra == 'foo'",
            {"python_version": "3.10"},
            "extra == 'foo'",
        ),
        (
            "(python_version >= '3.8' or sys_platform == 'win32') and extra == 'foo'",
            {"python_version": "3.7"},
            "sys_platform == 'win32' and extra == 'foo'",
        ),
        # extra: name in env is evaluated, including empty-tuple case.
        ("extra == 'a'", {"extra": "a"}, ""),
        ("extra == 'a'", {"extra": "b"}, EMPTY),
        ("extra == 'a'", {"extra": ()}, EMPTY),
        ("extra != 'a'", {"extra": ()}, ""),
        # extra: name not in env is preserved.
        ("extra == 'a'", {}, "extra == 'a'"),
        ("extra == 'a'", {"python_version": "3.10"}, "extra == 'a'"),
        # AtomicMultiMarker / AtomicMarkerUnion (compact extra forms).
        ("extra != 'a' and extra != 'b'", {"extra": ("c",)}, ""),
        ("extra != 'a' and extra != 'b'", {"extra": ("a",)}, EMPTY),
        ("extra != 'a' and extra != 'b'", {}, "extra != 'a' and extra != 'b'"),
        ("extra == 'a' or extra == 'b'", {"extra": ("a",)}, ""),
        ("extra == 'a' or extra == 'b'", {"extra": ("c",)}, EMPTY),
        ("extra == 'a' or extra == 'b'", {}, "extra == 'a' or extra == 'b'"),
    ],
)
def test_apply(marker_string: str, environment: dict[str, str], expected: str) -> None:
    m = parse_marker(marker_string)

    assert m.apply(environment) == parse_marker(expected)


@pytest.mark.parametrize(
    "marker, env",
    [
        (
            'platform_release >= "9.0" and platform_release < "11.0"',
            {"platform_release": "10.0"},
        )
    ],
)
def test_parse_version_like_markers(marker: str, env: dict[str, str]) -> None:
    m = parse_marker(marker)

    assert m.validate(env)


@pytest.mark.parametrize(
    ("marker", "implementation_version", "expected"),
    [
        ('implementation_version >= "7.3.9"', "7.3.15", True),
        ('implementation_version >= "7.3.9"', "7.3.9", True),
        ('implementation_version >= "7.3.9"', "7.3.8", False),
        ('implementation_version < "7.3.9"', "7.3.15", False),
        ('implementation_version < "7.3.9"', "7.3.8", True),
        ('implementation_version == "7.3.9"', "7.3.9", True),
        ('implementation_version == "7.3.9"', "7.3.9.0", True),
        ('implementation_version != "7.3.9"', "7.3.9", False),
        ('implementation_version != "7.3.9"', "7.3.9.0", False),
        ('implementation_version != "7.3.9"', "7.3.10", True),
        ('implementation_version ~= "7.3"', "7.10.0", True),
        ('implementation_version ~= "7.3"', "8.0.0", False),
        ('implementation_version in "7.3.9 7.3.10"', "7.3.10", True),
        ('implementation_version in "7.3.9 7.3.10"', "7.3.1", False),
        ('implementation_version in "7.3 8.0"', "7.3.15", True),
        ('implementation_version not in "7.3 8.0"', "7.3.15", False),
        (
            'implementation_name == "pypy" and implementation_version >= "7.3.9"',
            "7.3.15",
            True,
        ),
    ],
)
def test_implementation_version_marker_is_compared_as_version(
    marker: str, implementation_version: str, expected: bool
) -> None:
    environment = {
        "implementation_name": "pypy",
        "implementation_version": implementation_version,
    }
    m = parse_marker(marker)

    assert m.validate(environment) is expected
    assert m.invert().validate(environment) is (not expected)


@pytest.mark.parametrize(
    ("marker", "implementation_version", "expected"),
    [
        ('implementation_version === "7.3.9+local"', "7.3.9+local", True),
        # arbitrary equality is a string comparison: no normalization
        ('implementation_version === "7.3.9"', "7.3.9.0", False),
        ('implementation_version === "7.3.9"', "7.3.9", True),
        (
            'implementation_version >= "7.3" and implementation_version === "7.3.9"',
            "7.3.9",
            True,
        ),
    ],
)
def test_implementation_version_arbitrary_equality_is_compared_as_string(
    marker: str, implementation_version: str, expected: bool
) -> None:
    m = parse_marker(marker)

    assert m.validate({"implementation_version": implementation_version}) is expected


@pytest.mark.parametrize(
    "marker, expected",
    [
        ('python_version >= "3.6"', 'python_version >= "3.6"'),
        ('python_version >= "3.6" and extra == "foo"', 'python_version >= "3.6"'),
        (
            'python_version >= "3.6" and (extra == "foo" or extra == "bar")',
            'python_version >= "3.6"',
        ),
        (
            (
                'python_version >= "3.6" and (extra == "foo" or extra == "bar") or'
                ' implementation_name == "pypy"'
            ),
            'python_version >= "3.6" or implementation_name == "pypy"',
        ),
        (
            (
                'python_version >= "3.6" and extra == "foo" or implementation_name =='
                ' "pypy" and extra == "bar"'
            ),
            'python_version >= "3.6" or implementation_name == "pypy"',
        ),
        (
            (
                'python_version >= "3.6" or extra == "foo" and implementation_name =='
                ' "pypy" or extra == "bar"'
            ),
            "",
        ),
        ('extra == "foo"', ""),
        ('extra == "foo" or extra == "bar"', ""),
        # union with extras must collapse to "any" because the extras side of the union
        # is satisfiable.
        # Regression test for python-poetry/poetry#10910.
        (
            (
                'platform_machine == "aarch64" or platform_machine == "x86_64"'
                ' or extra == "asyncio"'
            ),
            "",
        ),
        (
            f'{UNNORMALIZED_MULTI} and (extra == "foo" or sys_platform == "linux")',
            UNNORMALIZED_MULTI,
        ),
    ],
)
def test_without_extras(marker: str, expected: str) -> None:
    m = parse_marker(marker)

    assert str(m.without_extras()) == expected


@pytest.mark.parametrize(
    "marker, excluded, expected",
    [
        ('python_version >= "3.6"', "implementation_name", 'python_version >= "3.6"'),
        ('python_version >= "3.6"', "python_version", "*"),
        ('python_version >= "3.6" and python_version < "3.11"', "python_version", "*"),
        (
            'python_version >= "3.6" and extra == "foo"',
            "extra",
            'python_version >= "3.6"',
        ),
        (
            'python_version >= "3.6" and (extra == "foo" or extra == "bar")',
            "python_version",
            'extra == "foo" or extra == "bar"',
        ),
        (
            (
                'python_version >= "3.6" and (extra == "foo" or extra == "bar") or'
                ' implementation_name == "pypy"'
            ),
            "python_version",
            'extra == "foo" or extra == "bar" or implementation_name == "pypy"',
        ),
        (
            (
                'python_version >= "3.6" and extra == "foo" or implementation_name =='
                ' "pypy" and extra == "bar"'
            ),
            "implementation_name",
            'python_version >= "3.6" and extra == "foo" or extra == "bar"',
        ),
        (
            (
                'python_version >= "3.6" or extra == "foo" and implementation_name =='
                ' "pypy" or extra == "bar"'
            ),
            "implementation_name",
            'python_version >= "3.6" or extra == "foo" or extra == "bar"',
        ),
        (
            'extra == "foo" and python_version >= "3.6" or python_version >= "3.6"',
            "extra",
            'python_version >= "3.6"',
        ),
        (
            (
                'python_version >= "2.7" and (python_version < "2.8"'
                ' or python_version >= "3.7") and python_version < "3.8"'
                ' and extra == "foo"'
            ),
            "extra",
            ('python_version == "2.7" or python_version == "3.7"'),
        ),
    ],
)
def test_exclude(marker: str, excluded: str, expected: str) -> None:
    m = parse_marker(marker)

    if expected == "*":
        assert m.exclude(excluded).is_any()
    else:
        assert str(m.exclude(excluded)) == expected


@pytest.mark.parametrize(
    "marker, only, expected",
    [
        ('python_version >= "3.6"', ["python_version"], 'python_version >= "3.6"'),
        ('python_version >= "3.6"', ["sys_platform"], ""),
        (
            'python_version >= "3.6" and extra == "foo"',
            ["python_version"],
            'python_version >= "3.6"',
        ),
        ('python_version >= "3.6" and extra == "foo"', ["sys_platform"], ""),
        ('python_version >= "3.6" or extra == "foo"', ["sys_platform"], ""),
        ('python_version >= "3.6" or extra == "foo"', ["python_version"], ""),
        (
            'python_version >= "3.6" and (extra == "foo" or extra == "bar")',
            ["extra"],
            'extra == "foo" or extra == "bar"',
        ),
        (
            (
                'python_version >= "3.6" and (extra == "foo" or extra == "bar") or'
                ' implementation_name == "pypy"'
            ),
            ["implementation_name"],
            "",
        ),
        (
            (
                'python_version >= "3.6" and (extra == "foo" or extra == "bar") or'
                ' implementation_name == "pypy"'
            ),
            ["implementation_name", "extra"],
            'extra == "foo" or extra == "bar" or implementation_name == "pypy"',
        ),
        (
            (
                'python_version >= "3.6" and (extra == "foo" or extra == "bar") or'
                ' implementation_name == "pypy"'
            ),
            ["implementation_name", "python_version"],
            'python_version >= "3.6" or implementation_name == "pypy"',
        ),
        (
            (
                'python_version >= "3.6" and extra == "foo" or implementation_name =='
                ' "pypy" and extra == "bar"'
            ),
            ["implementation_name", "extra"],
            'extra == "foo" or implementation_name == "pypy" and extra == "bar"',
        ),
    ],
)
def test_only(marker: str, only: list[str], expected: str) -> None:
    m = parse_marker(marker)

    assert str(m.only(*only)) == expected


@pytest.mark.parametrize(
    ("marker", "constraint", "expected"),
    [
        ("", "~3.8", ""),
        ("<empty>", "~3.8", "<empty>"),
        ('sys_platform == "linux"', "~3.8", 'sys_platform == "linux"'),
        ('python_version == "3.8"', "~3.8", ""),
        ('python_version == "3.8"', ">=3.8.7,<3.9.0", ""),
        ('python_version == "3.8" or python_version >= "3.9"', ">=3.8.0,<4.0.0", ""),
        ('python_version == "3.8" or python_version >= "3.9"', ">=3.8.7,<4.0.0", ""),
        ('python_version > "3.7"', "~3.8", ""),
        ('python_version > "3.8"', "~3.8", "<empty>"),
        ('python_version >= "3.8"', "~3.8", ""),
        ('python_version >= "3.9"', "~3.8", "<empty>"),
        ('python_version == "3.9"', ">=3.9", 'python_version == "3.9"'),
        ('python_version <= "3.9"', ">=3.9", 'python_version == "3.9"'),
        ('python_version < "3.10"', ">=3.9", 'python_version == "3.9"'),
        ('python_version <= "3.10"', ">=3.9", 'python_version <= "3.10"'),
        ('python_version < "3.11"', ">=3.9", 'python_version < "3.11"'),
        ('python_full_version >= "3.8.0"', "~3.8", ""),
        ('python_full_version >= "3.8.1"', "~3.8", 'python_full_version >= "3.8.1"'),
        ('python_full_version < "3.8.0"', "~3.8", "<empty>"),
        ('python_version >= "3.8" and python_version < "3.9"', "~3.8", ""),
        ('python_version >= "3.7" and python_version < "4.0"', "~3.8", ""),
        (
            'python_full_version >= "3.8.1" and python_version < "3.9"',
            "~3.8",
            'python_full_version >= "3.8.1"',
        ),
        (
            'python_version >= "3.8" and python_full_version < "3.8.2"',
            "~3.8",
            'python_full_version < "3.8.2"',
        ),
        (
            'python_version >= "3.8" and sys_platform == "linux" and python_version < "3.9"',
            "~3.8",
            'sys_platform == "linux"',
        ),
        ('python_version < "3.8" or python_version >= "3.9"', "~3.9", ""),
        (
            'python_version < "3.8" or python_version >= "3.9"',
            ">=3.7",
            'python_version == "3.7" or python_version >= "3.9"',
        ),
        ('python_version < "3.8" or python_version >= "3.9"', "~3.7", ""),
        (
            'python_version < "3.8" or python_version >= "3.9"',
            "<=3.10",
            'python_version < "3.8" or python_version >= "3.9"',
        ),
        (
            'python_version == "3.8" or sys_platform == "linux"',
            "~3.8",
            "",
        ),
        (
            (
                'python_version < "3.8"'
                ' or python_version >= "3.9" and sys_platform == "linux"'
            ),
            "~3.9",
            'sys_platform == "linux"',
        ),
        ('python_version < "3.8" or python_version >= "3.9"', "~3.7 || ~3.9", ""),
        (
            'python_version < "3.8" or python_version >= "3.9"',
            "~3.6 || ~3.8",
            'python_version == "3.6"',
        ),
        (
            (
                'python_version < "3.8" or sys_platform == "linux"'
                ' or python_version >= "3.9"'
            ),
            "~3.7 || ~3.9",
            "",
        ),
        (
            (
                'python_version < "3.8" or sys_platform == "linux"'
                ' or python_version >= "3.9" or sys_platform == "win32"'
            ),
            "~3.7 || ~3.9",
            "",
        ),
        (
            '(python_version == "3.8" or platform_system == "Linux") and sys_platform == "darwin"',
            "~3.8",
            'sys_platform == "darwin"',
        ),
    ],
)
def test_reduce_by_python_constraint(
    marker: str, constraint: str, expected: str
) -> None:
    m = parse_marker(marker)
    c = parse_version_constraint(constraint)

    assert str(m.reduce_by_python_constraint(c)) == expected


def test_union_of_a_single_marker_is_the_single_marker() -> None:
    union = MarkerUnion.of(SingleMarker("python_version", ">= 2.7"))

    assert SingleMarker("python_version", ">= 2.7") == union


def test_union_of_multi_with_a_containing_single() -> None:
    single = parse_marker('python_version >= "2.7"')
    multi = parse_marker('python_version >= "2.7" and extra == "foo"')
    union = multi.union(single)

    assert union == single


@pytest.mark.parametrize(
    "marker, inverse",
    [
        ('implementation_name == "pypy"', 'implementation_name != "pypy"'),
        ('implementation_name === "pypy"', 'implementation_name != "pypy"'),
        ('implementation_name != "pypy"', 'implementation_name == "pypy"'),
        ('python_version in "2.7, 3.0, 3.1"', 'python_version not in "2.7, 3.0, 3.1"'),
        ('python_version not in "2.7, 3.0, 3.1"', 'python_version in "2.7, 3.0, 3.1"'),
        ('python_version < "3.6"', 'python_version >= "3.6"'),
        ('python_version >= "3.6"', 'python_version < "3.6"'),
        ('python_version <= "3.6"', 'python_version > "3.6"'),
        ('python_version > "3.6"', 'python_version <= "3.6"'),
        (
            'python_version > "3.6" or implementation_name == "pypy"',
            'python_version <= "3.6" and implementation_name != "pypy"',
        ),
        (
            'python_version <= "3.6" and implementation_name != "pypy"',
            'python_version > "3.6" or implementation_name == "pypy"',
        ),
        (
            'python_version ~= "3.6"',
            'python_version < "3.6" or python_version >= "4.0"',
        ),
        (
            'python_full_version ~= "3.6.3"',
            'python_full_version < "3.6.3" or python_full_version >= "3.7.0"',
        ),
        ('"tegra" in platform_release', '"tegra" not in platform_release'),
        ('"tegra" not in platform_release', '"tegra" in platform_release'),
    ],
)
def test_invert(marker: str, inverse: str) -> None:
    m = parse_marker(marker)

    assert parse_marker(inverse) == m.invert()


@pytest.mark.parametrize(("operator", "expected"), [("in", True), ("not in", False)])
def test_single_marker_swapped_name_value_is_not_normalised(
    operator: str, expected: bool
) -> None:
    m1 = parse_marker(f'sys_platform {operator} "darwin linux"')
    m2 = parse_marker(f'"darwin linux" {operator} sys_platform')

    assert m1 != m2
    assert str(m2) == f'"darwin linux" {operator} sys_platform'
    assert m1.validate({"sys_platform": "linux"}) is expected
    assert m2.validate({"sys_platform": "linux"}) is not expected


@pytest.mark.parametrize(
    ("marker", "expected"),
    [
        (
            'extra == "a" and extra == "b" or extra == "a" and extra != "b"',
            'extra == "a"',
        ),
        (
            (
                'extra == "a" and extra == "b" or extra == "a" and extra != "b"'
                ' or extra != "a" and extra == "b" or extra != "a" and extra != "b"'
            ),
            "",
        ),
        (
            (
                'extra == "a" and extra != "b" or extra != "a" and extra == "b"'
                ' or extra != "a" and extra != "b"'
            ),
            'extra != "a" or extra != "b"',
        ),
        (
            (
                'sys_platform == "linux" and extra == "a" and extra == "b"'
                ' or sys_platform == "linux" and extra == "a" and extra != "b"'
            ),
            'sys_platform == "linux" and extra == "a"',
        ),
        # not redundant because both extras differ
        (
            'extra == "a" and extra == "b" or extra != "a" and extra != "b"',
            'extra == "a" and extra == "b" or extra != "a" and extra != "b"',
        ),
        # not redundant because the platforms differ
        (
            (
                'sys_platform == "linux" and extra == "a" and extra == "b"'
                ' or sys_platform == "win32" and extra == "a" and extra != "b"'
            ),
            (
                'sys_platform == "linux" and extra == "a" and extra == "b"'
                ' or sys_platform == "win32" and extra == "a" and extra != "b"'
            ),
        ),
    ],
)
def test_union_should_drop_redundant_extras(marker: str, expected: str) -> None:
    assert str(parse_marker(marker)) == expected


@pytest.mark.parametrize(
    "marker, expected",
    [
        (
            (
                'python_version >= "3.6" or python_version < "3.7" or python_version <'
                ' "3.6"'
            ),
            'python_version >= "3.6" or python_version < "3.7"',
        ),
    ],
)
def test_union_should_drop_markers_if_their_complement_is_present(
    marker: str, expected: str
) -> None:
    m = parse_marker(marker)

    assert parse_marker(expected) == m


@pytest.mark.parametrize(
    ("extras", "expected"),
    [
        (set(), True),
        ({"a"}, False),
        ({"a", "b"}, True),
        ({"a", "c"}, False),
        ({"a", "d"}, False),
        ({"a", "c", "d"}, True),
    ],
)
def test_union_of_partially_inverse_extra_markers_keeps_conjunction(
    extras: set[str], expected: bool
) -> None:
    m1 = parse_marker('extra != "a" or extra == "b"')
    m2 = parse_marker('extra == "a" and extra == "c" and extra == "d"')

    assert m1.union(m2).validate({"extra": extras}) is expected
    assert m2.union(m1).validate({"extra": extras}) is expected


def test_inverse_atomic_markers() -> None:
    m1 = parse_marker('sys_platform == "win32" or sys_platform == "linux"')
    m2 = parse_marker('sys_platform != "win32" and sys_platform != "linux"')

    assert m1.intersect(m2).is_empty()
    assert m2.intersect(m1).is_empty()
    assert m1.union(m2).is_any()
    assert m2.union(m1).is_any()


def test_partially_inverse_atomic_markers() -> None:
    m1 = parse_marker('sys_platform == "win32" or sys_platform == "linux"')
    m2 = parse_marker('sys_platform != "win32" and sys_platform != "darwin"')

    assert str(m1.intersect(m2)) == 'sys_platform == "linux"'
    assert str(m2.intersect(m1)) == 'sys_platform == "linux"'
    assert str(m1.union(m2)) == 'sys_platform != "darwin"'
    assert str(m2.union(m1)) == 'sys_platform != "darwin"'


def test_atomic_marker_union_is_any() -> None:
    m1 = parse_marker('platform_machine != "arm64" and platform_machine != "aarch64"')
    m2 = parse_marker('platform_machine != "darwin" and platform_machine != "x86_64"')

    assert m1.union(m2).is_any()
    assert m2.union(m1).is_any()


def test_atomic_marker_union_is_single() -> None:
    m1 = parse_marker('platform_machine != "arm64" and platform_machine != "aarch64"')
    m2 = parse_marker('platform_machine != "arm64" and platform_machine != "x86_64"')

    result1 = m1.union(m2)
    assert str(result1) == 'platform_machine != "arm64"'
    assert isinstance(result1, SingleMarker)

    result2 = m2.union(m1)
    assert str(result2) == 'platform_machine != "arm64"'
    assert isinstance(result2, SingleMarker)


@pytest.mark.parametrize(
    "scheme, marker, expected",
    [
        ("empty", EmptyMarker(), EmptyMarker()),
        ("any", AnyMarker(), AnyMarker()),
        (
            "A_",
            SingleMarker("python_version", ">=3.7"),
            SingleMarker("python_version", ">=3.7"),
        ),
        (
            "AB_",
            MultiMarker(
                SingleMarker("python_version", ">=3.7"),
                SingleMarker("python_version", "<3.9"),
            ),
            MultiMarker(
                SingleMarker("python_version", ">=3.7"),
                SingleMarker("python_version", "<3.9"),
            ),
        ),
        (
            "A+B_",
            MarkerUnion(
                SingleMarker("python_version", "<3.7"),
                SingleMarker("python_version", ">=3.9"),
            ),
            MarkerUnion(
                SingleMarker("python_version", "<3.7"),
                SingleMarker("python_version", ">=3.9"),
            ),
        ),
        (
            "(A+B)(C+D)_",
            MultiMarker(
                MarkerUnion(
                    SingleMarker("python_version", ">=3.7"),
                    SingleMarker("sys_platform", "win32"),
                ),
                MarkerUnion(
                    SingleMarker("python_version", "<3.9"),
                    SingleMarker("sys_platform", "linux"),
                ),
            ),
            MultiMarker(
                MarkerUnion(
                    SingleMarker("python_version", ">=3.7"),
                    SingleMarker("sys_platform", "win32"),
                ),
                MarkerUnion(
                    SingleMarker("python_version", "<3.9"),
                    SingleMarker("sys_platform", "linux"),
                ),
            ),
        ),
        (
            "AB+AC_A(B+C)",
            MarkerUnion(
                MultiMarker(
                    SingleMarker("python_version", ">=3.7"),
                    SingleMarker("python_version", "<3.9"),
                ),
                MultiMarker(
                    SingleMarker("python_version", ">=3.7"),
                    SingleMarker("sys_platform", "linux"),
                ),
            ),
            MultiMarker(
                SingleMarker("python_version", ">=3.7"),
                MarkerUnion(
                    SingleMarker("python_version", "<3.9"),
                    SingleMarker("sys_platform", "linux"),
                ),
            ),
        ),
        (
            "A+BC_(A+B)(A+C)",
            MarkerUnion(
                SingleMarker("python_version", "<3.7"),
                MultiMarker(
                    SingleMarker("python_version", ">=3.9"),
                    SingleMarker("sys_platform", "linux"),
                ),
            ),
            MultiMarker(
                MarkerUnion(
                    SingleMarker("python_version", "<3.7"),
                    SingleMarker("python_version", ">=3.9"),
                ),
                MarkerUnion(
                    SingleMarker("python_version", "<3.7"),
                    SingleMarker("sys_platform", "linux"),
                ),
            ),
        ),
        (
            "(A+B(C+D))(E+F)_(A+B)(A+C+D)(E+F)",
            MultiMarker(
                MarkerUnion(
                    SingleMarker("python_version", ">=3.9"),
                    MultiMarker(
                        SingleMarker("implementation_name", "cpython"),
                        MarkerUnion(
                            SingleMarker("python_version", "<3.7"),
                            SingleMarker("python_version", ">=3.8"),
                        ),
                    ),
                ),
                MarkerUnion(
                    SingleMarker("sys_platform", "win32"),
                    SingleMarker("sys_platform", "linux"),
                ),
            ),
            MultiMarker(
                MarkerUnion(
                    SingleMarker("python_version", ">=3.9"),
                    SingleMarker("implementation_name", "cpython"),
                ),
                MarkerUnion(
                    SingleMarker("python_version", ">=3.8"),
                    SingleMarker("python_version", "<3.7"),
                ),
                AtomicMarkerUnion(
                    "sys_platform",
                    UnionConstraint(
                        parse_generic_constraint("win32"),
                        parse_generic_constraint("linux"),
                    ),
                ),
            ),
        ),
        (
            "A(B+C)+(D+E)(F+G)_(A+D+E)(B+C+D+E)(A+F+G)(B+C+F+G)",
            MarkerUnion(
                MultiMarker(
                    SingleMarker("sys_platform", "!=win32"),
                    MarkerUnion(
                        SingleMarker("python_version", "<3.7"),
                        SingleMarker("python_version", ">=3.9"),
                    ),
                ),
                MultiMarker(
                    MarkerUnion(
                        SingleMarker("python_version", "<3.8"),
                        SingleMarker("python_version", ">=3.9"),
                    ),
                    MarkerUnion(
                        SingleMarker("sys_platform", "!=linux"),
                        SingleMarker("python_version", ">=3.9"),
                    ),
                ),
            ),
            MultiMarker(
                MarkerUnion(
                    SingleMarker("python_version", "<3.8"),
                    SingleMarker("python_version", ">=3.9"),
                ),
                MarkerUnion(
                    SingleMarker("python_version", "<3.7"),
                    SingleMarker("python_version", ">=3.9"),
                    SingleMarker("sys_platform", "!=linux"),
                ),
            ),
        ),
    ],
)
def test_cnf(scheme: str, marker: BaseMarker, expected: BaseMarker) -> None:
    assert cnf(marker) == expected


@pytest.mark.parametrize(
    "scheme, marker, expected",
    [
        ("empty", EmptyMarker(), EmptyMarker()),
        ("any", AnyMarker(), AnyMarker()),
        (
            "A_",
            SingleMarker("python_version", ">=3.7"),
            SingleMarker("python_version", ">=3.7"),
        ),
        (
            "AB_",
            MultiMarker(
                SingleMarker("python_version", ">=3.7"),
                SingleMarker("python_version", "<3.9"),
            ),
            MultiMarker(
                SingleMarker("python_version", ">=3.7"),
                SingleMarker("python_version", "<3.9"),
            ),
        ),
        (
            "A+B_",
            MarkerUnion(
                SingleMarker("python_version", "<3.7"),
                SingleMarker("python_version", ">=3.9"),
            ),
            MarkerUnion(
                SingleMarker("python_version", "<3.7"),
                SingleMarker("python_version", ">=3.9"),
            ),
        ),
        (
            "AB+AC_",
            MarkerUnion(
                MultiMarker(
                    SingleMarker("python_version", ">=3.7"),
                    SingleMarker("python_version", "<3.9"),
                ),
                MultiMarker(
                    SingleMarker("python_version", ">=3.7"),
                    SingleMarker("sys_platform", "linux"),
                ),
            ),
            MarkerUnion(
                MultiMarker(
                    SingleMarker("python_version", ">=3.7"),
                    SingleMarker("python_version", "<3.9"),
                ),
                MultiMarker(
                    SingleMarker("python_version", ">=3.7"),
                    SingleMarker("sys_platform", "linux"),
                ),
            ),
        ),
        (
            "A(B+C)_AB+AC",
            MultiMarker(
                SingleMarker("python_version", ">=3.7"),
                MarkerUnion(
                    SingleMarker("python_version", "<3.9"),
                    SingleMarker("sys_platform", "linux"),
                ),
            ),
            MarkerUnion(
                MultiMarker(
                    SingleMarker("python_version", ">=3.7"),
                    SingleMarker("python_version", "<3.9"),
                ),
                MultiMarker(
                    SingleMarker("python_version", ">=3.7"),
                    SingleMarker("sys_platform", "linux"),
                ),
            ),
        ),
        (
            "(A+B)(C+D)_AC+AD+BC+BD",
            MultiMarker(
                MarkerUnion(
                    SingleMarker("python_version", ">=3.7"),
                    SingleMarker("sys_platform", "win32"),
                ),
                MarkerUnion(
                    SingleMarker("python_version", "<3.9"),
                    SingleMarker("sys_platform", "linux"),
                ),
            ),
            MarkerUnion(
                MultiMarker(
                    SingleMarker("python_version", ">=3.7"),
                    SingleMarker("python_version", "<3.9"),
                ),
                MultiMarker(
                    SingleMarker("python_version", ">=3.7"),
                    SingleMarker("sys_platform", "linux"),
                ),
                MultiMarker(
                    SingleMarker("sys_platform", "win32"),
                    SingleMarker("python_version", "<3.9"),
                ),
            ),
        ),
        (
            "A(B+C)+(D+E)(F+G)_AB+AC+DF+DG+EF+DG",
            MarkerUnion(
                MultiMarker(
                    SingleMarker("sys_platform", "win32"),
                    MarkerUnion(
                        SingleMarker("python_version", "<3.7"),
                        SingleMarker("python_version", ">=3.9"),
                    ),
                ),
                MultiMarker(
                    MarkerUnion(
                        SingleMarker("python_version", "<3.8"),
                        SingleMarker("python_version", ">=3.9"),
                    ),
                    MarkerUnion(
                        SingleMarker("sys_platform", "linux"),
                        SingleMarker("python_version", ">=3.9"),
                    ),
                ),
            ),
            MarkerUnion(
                MultiMarker(
                    SingleMarker("sys_platform", "win32"),
                    SingleMarker("python_version", "<3.7"),
                ),
                SingleMarker("python_version", ">=3.9"),
                MultiMarker(
                    SingleMarker("python_version", "<3.8"),
                    SingleMarker("sys_platform", "linux"),
                ),
            ),
        ),
        (
            "(A+B(C+D))(E+F)_AE+AF+BCE+BCF+BDE+BDF",
            MultiMarker(
                MarkerUnion(
                    SingleMarker("python_version", ">=3.9"),
                    MultiMarker(
                        SingleMarker("implementation_name", "cpython"),
                        MarkerUnion(
                            SingleMarker("python_version", "<3.7"),
                            SingleMarker("python_version", ">=3.8"),
                        ),
                    ),
                ),
                MarkerUnion(
                    SingleMarker("sys_platform", "win32"),
                    SingleMarker("sys_platform", "linux"),
                ),
            ),
            MarkerUnion(
                MultiMarker(
                    SingleMarker("python_version", ">=3.9"),
                    AtomicMarkerUnion(
                        "sys_platform",
                        UnionConstraint(
                            parse_generic_constraint("win32"),
                            parse_generic_constraint("linux"),
                        ),
                    ),
                ),
                MultiMarker(
                    SingleMarker("implementation_name", "cpython"),
                    SingleMarker("python_version", "<3.7"),
                    AtomicMarkerUnion(
                        "sys_platform",
                        UnionConstraint(
                            parse_generic_constraint("win32"),
                            parse_generic_constraint("linux"),
                        ),
                    ),
                ),
                MultiMarker(
                    SingleMarker("implementation_name", "cpython"),
                    SingleMarker("python_version", ">=3.8"),
                    AtomicMarkerUnion(
                        "sys_platform",
                        UnionConstraint(
                            parse_generic_constraint("win32"),
                            parse_generic_constraint("linux"),
                        ),
                    ),
                ),
            ),
        ),
    ],
)
def test_dnf(scheme: str, marker: BaseMarker, expected: BaseMarker) -> None:
    assert dnf(marker) == expected


def test_single_markers_are_found_in_complex_intersection() -> None:
    m1 = parse_marker('implementation_name != "pypy" and python_version <= "3.6"')
    m2 = parse_marker(
        'python_version >= "3.6" and python_version < "4.0" and implementation_name =='
        ' "cpython"'
    )
    intersection = m1.intersect(m2)
    assert (
        str(intersection)
        == 'implementation_name == "cpython" and python_version == "3.6"'
    )


@pytest.mark.parametrize(
    "marker1, marker2",
    [
        (
            (
                '(platform_system != "Windows" or platform_machine != "x86") and'
                ' python_version == "3.8"'
            ),
            'platform_system == "Windows" and platform_machine == "x86"',
        ),
        # Following example via
        # https://github.com/python-poetry/poetry-plugin-export/issues/163
        (
            (
                'python_version >= "3.8" and python_version < "3.11" and'
                ' (python_version > "3.9" or platform_system != "Windows" or'
                ' platform_machine != "x86") or python_version >= "3.11" and'
                ' python_version < "3.12"'
            ),
            (
                'python_version == "3.8" and platform_system == "Windows" and'
                ' platform_machine == "x86" or python_version == "3.9" and'
                ' platform_system == "Windows" and platform_machine == "x86"'
            ),
        ),
    ],
)
def test_empty_marker_is_found_in_complex_intersection(
    marker1: str, marker2: str
) -> None:
    m1 = parse_marker(marker1)
    m2 = parse_marker(marker2)
    assert m1.intersect(m2).is_empty()
    assert m2.intersect(m1).is_empty()


def test_empty_marker_is_found_in_complex_parse() -> None:
    marker = parse_marker(
        '(python_implementation != "pypy" or python_version != "3.6") and '
        '((python_implementation != "pypy" and python_version != "3.6") or'
        ' (python_implementation == "pypy" and python_version == "3.6")) and '
        '(python_implementation == "pypy" or python_version == "3.6")'
    )
    assert marker.is_empty()


def test_complex_union() -> None:
    """
    real world example on the way to get mutually exclusive markers
    for numpy(>=1.21.2) of https://pypi.org/project/opencv-python/4.6.0.66/
    """
    markers = [
        parse_marker(m)
        for m in [
            (
                'python_version < "3.7" and python_version >= "3.6"'
                ' and platform_system == "Darwin" and platform_machine == "arm64"'
            ),
            (
                'python_version >= "3.10" or python_version >= "3.9"'
                ' and platform_system == "Darwin" and platform_machine == "arm64"'
            ),
            (
                'python_version >= "3.8" and platform_system == "Darwin"'
                ' and platform_machine == "arm64" and python_version < "3.9"'
            ),
            (
                'python_version >= "3.7" and platform_system == "Darwin"'
                ' and platform_machine == "arm64" and python_version < "3.8"'
            ),
        ]
    ]
    assert (
        str(union(*markers))
        == 'platform_system == "Darwin" and platform_machine == "arm64"'
        ' and python_version >= "3.6" or python_version >= "3.10"'
    )


def test_complex_intersection() -> None:
    """
    inverse of real world example on the way to get mutually exclusive markers
    for numpy(>=1.21.2) of https://pypi.org/project/opencv-python/4.6.0.66/
    """
    markers = [
        parse_marker(m).invert()
        for m in [
            (
                'python_version < "3.7" and python_version >= "3.6"'
                ' and platform_system == "Darwin" and platform_machine == "arm64"'
            ),
            (
                'python_version >= "3.10" or python_version >= "3.9"'
                ' and platform_system == "Darwin" and platform_machine == "arm64"'
            ),
            (
                'python_version >= "3.8" and platform_system == "Darwin"'
                ' and platform_machine == "arm64" and python_version < "3.9"'
            ),
            (
                'python_version >= "3.7" and platform_system == "Darwin"'
                ' and platform_machine == "arm64" and python_version < "3.8"'
            ),
        ]
    ]
    assert (
        str(dnf(intersection(*markers).invert()))
        == 'platform_system == "Darwin" and platform_machine == "arm64"'
        ' and python_version >= "3.6" or python_version >= "3.10"'
    )


@pytest.mark.parametrize("conjunctive", [True, False], ids=["cnf", "dnf"])
def test_normalization_absorbs_redundant_products(conjunctive: bool) -> None:
    # Distributing all choices would build over a million combinations, but
    # only three clauses are needed. The last pair shares a different marker.
    platform = parse_marker('sys_platform == "linux"')
    python = parse_marker('python_version >= "3.12"')
    extras = [parse_marker(f'extra == "e{i}"') for i in range(20)]
    outer, inner = (
        (MarkerUnion, MultiMarker) if conjunctive else (MultiMarker, MarkerUnion)
    )
    expression = outer(
        *(inner(platform, extra) for extra in extras),
        inner(python, extras[0]),
    )
    normalized = cnf(expression) if conjunctive else dnf(expression)
    expected = inner.of(
        outer.of(platform, python),
        outer.of(platform, extras[0]),
        outer.of(*extras),
    )
    assert normalized == expected


@pytest.mark.parametrize("shared_platform", [False, True])
def test_union_of_many_version_ranges(shared_platform: bool) -> None:
    # Like pip-licenses 6.0.2: each gap between ranges excludes one release.
    # Distributing all bounds at once would produce 2**59 combinations.
    platform = ' and sys_platform == "linux"' if shared_platform else ""
    ranges = [
        f'(python_full_version > "3.10.{i}"'
        f' and python_full_version < "3.10.{i + 1}"{platform})'
        for i in range(59)
    ]

    marker = parse_marker(" or ".join(ranges))

    for patch in range(60):
        assert not marker.validate(
            {"python_full_version": f"3.10.{patch}", "sys_platform": "linux"}
        )
    assert marker.validate(
        {"python_full_version": "3.10.12.1", "sys_platform": "linux"}
    )
    assert marker.validate(
        {"python_full_version": "3.10.12.1", "sys_platform": "win32"}
    ) == (not shared_platform)


def test_cnf_preserves_full_version_bounds_with_minor_version_markers() -> None:
    marker = MarkerUnion(
        MultiMarker(
            parse_marker('python_version > "3.10"'),
            parse_marker('sys_platform == "win32"'),
        ),
        parse_marker('python_version < "3.9"'),
        parse_marker('python_full_version < "3.10.0"'),
        parse_marker('python_full_version == "3.10.0"'),
    )
    env = {
        "python_version": "3.10",
        "python_full_version": "3.10.0rc1",
        "sys_platform": "linux",
    }
    assert marker.validate(env)
    assert cnf(marker).validate(env)


def test_dnf_preserves_strict_bounds_on_post_releases() -> None:
    marker = MultiMarker(
        parse_marker('python_full_version > "3.9.0.post1"'),
        MarkerUnion(
            parse_marker('python_full_version == "3.9.0.post2"'),
            parse_marker('sys_platform == "linux"'),
        ),
        parse_marker('python_full_version > "3.9.0"'),
    )
    env = {"python_full_version": "3.9.0.post2", "sys_platform": "win32"}
    assert not marker.validate(env)
    assert not dnf(marker).validate(env)


def test_complex_intersection_with_itertools_product_duplicates() -> None:
    """
    Real-world example from https://github.com/python-poetry/poetry/issues/10250.
    (Only occurs if the solver takes an unfortunate path.)
    Takes a long time without filtering duplicates from the itertools.product()
    in cnf/dnf early.
    """
    m1 = parse_marker(
        '(python_version > "3.9" or platform_system != "Windows"'
        ' or platform_machine != "x86") and (python_version != "3.10"'
        ' or platform_system != "Windows" or platform_python_implementation == "PyPy")'
    )
    m2 = parse_marker(
        '(platform_system != "Windows" or platform_machine != "x86"'
        ' or python_version >= "3.10" and python_version < "3.12")'
        ' and (sys_platform != "darwin" or platform_machine != "arm64")'
        ' and python_version <= "3.11" and (platform_system != "Windows"'
        ' or platform_python_implementation == "PyPy" or python_version == "3.9"'
        ' or python_version == "3.11") and python_version >= "3.9"'
        ' and (platform_system != "Windows" or platform_python_implementation == "PyPy"'
        ' or platform_machine != "x86" or python_version == "3.11")'
    )

    assert str(m1.intersect(m2)) == (
        '(python_version > "3.9" or platform_system != "Windows"'
        ' or platform_machine != "x86") and (python_version != "3.10"'
        ' or platform_system != "Windows" or platform_python_implementation == "PyPy")'
        ' and (platform_system != "Windows" or platform_machine != "x86"'
        ' or python_version >= "3.10") and python_version <= "3.11"'
        ' and (sys_platform != "darwin" or platform_machine != "arm64") and'
        ' (platform_system != "Windows" or platform_python_implementation == "PyPy"'
        ' or python_version == "3.9" or python_version == "3.11")'
        ' and python_version >= "3.9" and (platform_system != "Windows"'
        ' or platform_python_implementation == "PyPy" or platform_machine != "x86"'
        ' or python_version == "3.11")'
    )


def test_complex_union_is_deterministic() -> None:
    """
    This test might fail sporadically if marker operations are not deterministic!
    """
    m1 = parse_marker(
        'sys_platform != "darwin" and python_version >= "3.12"'
        ' and platform_system != "Emscripten" and (python_version < "4.0"'
        ' and sys_platform == "linux" and extra == "stretch"'
        ' or platform_system == "Windows" or extra == "test"'
        ' and sys_platform == "win32")'
    )
    m2 = parse_marker(
        'sys_platform == "linux" and python_version >= "3.12"'
        ' and platform_system == "Emscripten" and python_version < "4.0"'
        ' and extra == "stretch" or sys_platform == "win32"'
        ' and python_version >= "3.12" and platform_system == "Emscripten"'
        ' and extra == "test"'
    )
    assert str(m1.union(m2)) == (
        'sys_platform != "darwin" and python_version >= "3.12"'
        ' and platform_system == "Windows" or sys_platform == "linux"'
        ' and python_version >= "3.12" and python_version < "4.0"'
        ' and extra == "stretch" or (sys_platform == "linux" or sys_platform == "win32")'
        ' and python_version >= "3.12"'
        ' and extra == "stretch" and extra == "test" and python_version < "4.0"'
        ' or sys_platform == "win32" and python_version >= "3.12" and extra == "test"'
    )


@pytest.mark.parametrize("reverse", [False, True])
def test_union_absorbs_marker_with_different_order(reverse: bool) -> None:
    """(A and (B or C)) or B or C -> B or C, independent of the order of B and C"""
    m = parse_marker(
        'platform_machine != "arm64"'
        ' and (sys_platform == "linux" or sys_platform == "win32")'
    )
    others = ['sys_platform == "linux"', 'sys_platform == "win32"']
    if reverse:
        others.reverse()

    for other in others:
        m = m.union(parse_marker(other))

    assert str(m) in {" or ".join(others), " or ".join(reversed(others))}


@pytest.mark.parametrize("reverse", [False, True])
def test_intersection_absorbs_marker_with_different_order(reverse: bool) -> None:
    """(A or (B and C)) and B and C -> B and C, independent of the order of B and C"""
    m = parse_marker(
        'platform_machine == "arm64"'
        ' or sys_platform != "linux" and sys_platform != "win32"'
    )
    others = ['sys_platform != "linux"', 'sys_platform != "win32"']
    if reverse:
        others.reverse()

    for other in others:
        m = m.intersect(parse_marker(other))

    assert str(m) in {" and ".join(others), " and ".join(reversed(others))}


def test_union_avoids_combinatorial_explosion() -> None:
    """
    combinatorial explosion without AtomicMultiMarker and AtomicMarkerUnion
    based gevent constraint of sqlalchemy 2.0.7
    see https://github.com/python-poetry/poetry/issues/7689 for details
    """
    expected = (
        'python_full_version >= "3.11.0" and python_version < "4.0"'
        ' and (platform_machine == "aarch64" or platform_machine == "ppc64le"'
        ' or platform_machine == "x86_64" or platform_machine == "amd64"'
        ' or platform_machine == "AMD64" or platform_machine == "win32"'
        ' or platform_machine == "WIN32")'
    )
    m1 = parse_marker(expected)
    m2 = parse_marker(
        'python_full_version >= "3.11.0" and python_full_version < "4.0.0"'
        ' and (platform_machine == "aarch64" or platform_machine == "ppc64le"'
        ' or platform_machine == "x86_64" or platform_machine == "amd64"'
        ' or platform_machine == "AMD64" or platform_machine == "win32"'
        ' or platform_machine == "WIN32")'
    )
    assert str(m1.union(m2)) == expected
    assert str(m2.union(m1)) == expected


def test_intersection_avoids_combinatorial_explosion() -> None:
    """
    combinatorial explosion without AtomicMultiMarker and AtomicMarkerUnion
    based gevent constraint of sqlalchemy 2.0.7
    see https://github.com/python-poetry/poetry/issues/7689 for details
    """
    m1 = parse_marker(
        'python_full_version >= "3.11.0" and python_full_version < "4.0.0"'
    )
    m2 = parse_marker(
        'python_version >= "3" and (platform_machine == "aarch64" '
        'or platform_machine == "ppc64le" or platform_machine == "x86_64" '
        'or platform_machine == "amd64" or platform_machine == "AMD64" '
        'or platform_machine == "win32" or platform_machine == "WIN32")'
    )
    assert (
        str(m1.intersect(m2))
        == 'python_version >= "3.11" and python_full_version < "4.0.0"'
        ' and (platform_machine == "aarch64" or platform_machine == "ppc64le"'
        ' or platform_machine == "x86_64" or platform_machine == "amd64"'
        ' or platform_machine == "AMD64" or platform_machine == "win32"'
        ' or platform_machine == "WIN32")'
    )
    assert (
        str(m2.intersect(m1)) == 'python_version >= "3.11"'
        ' and (platform_machine == "aarch64" or platform_machine == "ppc64le"'
        ' or platform_machine == "x86_64" or platform_machine == "amd64"'
        ' or platform_machine == "AMD64" or platform_machine == "win32"'
        ' or platform_machine == "WIN32") and python_full_version < "4.0.0"'
    )


@pytest.mark.parametrize(
    ("marker1", "marker2", "expected"),
    [
        (
            (
                '(python_version < "3.9" or extra != "bigquery" and extra != "parquet"'
                ' and extra != "motherduck" and extra != "athena"'
                ' and extra != "synapse" and extra != "clickhouse"'
                ' and extra != "dremio" and extra != "lancedb"'
                ' and extra != "deltalake" and extra != "pyiceberg"'
                ' and python_version < "3.13") and extra != "postgres"'
                ' and extra != "redshift" and extra != "postgis"'
            ),
            (
                'python_version >= "3.12" and python_version < "3.13"'
                ' or extra != "databricks"'
            ),
            (
                '(python_version < "3.9" or extra != "bigquery" and extra != "parquet"'
                ' and extra != "motherduck" and extra != "athena"'
                ' and extra != "synapse" and extra != "clickhouse"'
                ' and extra != "dremio" and extra != "lancedb"'
                ' and extra != "deltalake" and extra != "pyiceberg")'
                ' and python_version < "3.13" and extra != "postgres"'
                ' and extra != "redshift" and extra != "postgis"'
                ' and (python_version == "3.12" or extra != "databricks")'
            ),
        ),
        (
            (
                'python_version < "3.7" and (python_version < "3.6"'
                ' or platform_system != "Darwin" or platform_machine != "arm64")'
            ),
            (
                '(python_version < "3.6" or platform_system != "Linux"'
                ' or platform_machine != "aarch64") and python_version < "3.9"'
            ),
            (
                'python_version < "3.7" and (python_version < "3.6"'
                ' or platform_system != "Darwin" or platform_machine != "arm64")'
                ' and (python_version < "3.6" or platform_system != "Linux"'
                ' or platform_machine != "aarch64")'
            ),
        ),
    ],
)
def test_intersection_no_endless_recursion(
    marker1: str, marker2: str, expected: str
) -> None:
    assert str(parse_marker(marker1).intersect(parse_marker(marker2))) == expected


@pytest.mark.parametrize(
    "python_version, python_full_version, "
    "expected_intersection_version, expected_union_version",
    [
        # python_version > 3.6 (equal to python_full_version >= 3.7.0)
        ('> "3.6"', '> "3.5.2"', '> "3.6"', '> "3.5.2"'),
        ('> "3.6"', '>= "3.5.2"', '> "3.6"', '>= "3.5.2"'),
        ('> "3.6"', '> "3.6.2"', '> "3.6"', '> "3.6.2"'),
        ('> "3.6"', '>= "3.6.2"', '> "3.6"', '>= "3.6.2"'),
        ('> "3.6"', '> "3.7.0"', '> "3.7.0"', '> "3.6"'),
        ('> "3.6"', '>= "3.7.0"', '> "3.6"', '> "3.6"'),
        ('> "3.6"', '> "3.7.1"', '> "3.7.1"', '> "3.6"'),
        ('> "3.6"', '>= "3.7.1"', '>= "3.7.1"', '> "3.6"'),
        ('> "3.6"', '== "3.6.2"', EMPTY, None),
        ('> "3.6"', '== "3.7.0"', '== "3.7.0"', '> "3.6"'),
        ('> "3.6"', '== "3.7.1"', '== "3.7.1"', '> "3.6"'),
        ('> "3.6"', '!= "3.6.2"', '> "3.6"', '!= "3.6.2"'),
        ('> "3.6"', '!= "3.7.0"', '> "3.7.0"', ""),
        ('> "3.6"', '!= "3.7.1"', None, ""),
        ('> "3.6"', '< "3.7.0"', EMPTY, ""),
        ('> "3.6"', '<= "3.7.0"', '== "3.7.0"', ""),
        ('> "3.6"', '< "3.7.1"', None, ""),
        ('> "3.6"', '<= "3.7.1"', None, ""),
        # python_version >= 3.6 (equal to python_full_version >= 3.6.0)
        ('>= "3.6"', '> "3.5.2"', '>= "3.6"', '> "3.5.2"'),
        ('>= "3.6"', '>= "3.5.2"', '>= "3.6"', '>= "3.5.2"'),
        ('>= "3.6"', '> "3.6.0"', '> "3.6.0"', '>= "3.6"'),
        ('>= "3.6"', '>= "3.6.0"', '>= "3.6"', '>= "3.6"'),
        ('>= "3.6"', '> "3.6.1"', '> "3.6.1"', '>= "3.6"'),
        ('>= "3.6"', '>= "3.6.1"', '>= "3.6.1"', '>= "3.6"'),
        ('>= "3.6"', '== "3.5.2"', EMPTY, None),
        ('>= "3.6"', '== "3.6.0"', '== "3.6.0"', '>= "3.6"'),
        ('>= "3.6"', '!= "3.5.2"', '>= "3.6"', '!= "3.5.2"'),
        ('>= "3.6"', '!= "3.6.0"', '> "3.6.0"', ""),
        ('>= "3.6"', '!= "3.6.1"', None, ""),
        ('>= "3.6"', '!= "3.7.1"', None, ""),
        ('>= "3.6"', '< "3.6.0"', EMPTY, ""),
        ('>= "3.6"', '<= "3.6.0"', '== "3.6.0"', ""),
        ('>= "3.6"', '< "3.6.1"', None, ""),  # '== "3.6.0"'
        ('>= "3.6"', '<= "3.6.1"', None, ""),
        # python_version < 3.6 (equal to python_full_version < 3.6.0)
        ('< "3.6"', '< "3.5.2"', '< "3.5.2"', '< "3.6"'),
        ('< "3.6"', '<= "3.5.2"', '<= "3.5.2"', '< "3.6"'),
        ('< "3.6"', '< "3.6.0"', '< "3.6"', '< "3.6"'),
        ('< "3.6"', '<= "3.6.0"', '< "3.6"', '<= "3.6.0"'),
        ('< "3.6"', '< "3.6.1"', '< "3.6"', '< "3.6.1"'),
        ('< "3.6"', '<= "3.6.1"', '< "3.6"', '<= "3.6.1"'),
        ('< "3.6"', '== "3.5.2"', '== "3.5.2"', '< "3.6"'),
        ('< "3.6"', '== "3.6.0"', EMPTY, '<= "3.6.0"'),
        ('< "3.6"', '!= "3.5.2"', None, ""),
        ('< "3.6"', '!= "3.6.0"', '< "3.6"', '!= "3.6.0"'),
        ('< "3.6"', '> "3.6.0"', EMPTY, '!= "3.6.0"'),
        ('< "3.6"', '>= "3.6.0"', EMPTY, ""),
        ('< "3.6"', '> "3.5.2"', None, ""),
        ('< "3.6"', '>= "3.5.2"', None, ""),
        # python_version <= 3.6 (equal to python_full_version < 3.7.0)
        ('<= "3.6"', '< "3.6.1"', '< "3.6.1"', '<= "3.6"'),
        ('<= "3.6"', '<= "3.6.1"', '<= "3.6.1"', '<= "3.6"'),
        ('<= "3.6"', '< "3.7.0"', '<= "3.6"', '<= "3.6"'),
        ('<= "3.6"', '<= "3.7.0"', '<= "3.6"', '<= "3.7.0"'),
        ('<= "3.6"', '== "3.6.1"', '== "3.6.1"', '<= "3.6"'),
        ('<= "3.6"', '== "3.7.0"', EMPTY, '<= "3.7.0"'),
        ('<= "3.6"', '!= "3.6.1"', None, ""),
        ('<= "3.6"', '!= "3.7.0"', '<= "3.6"', '!= "3.7.0"'),
        ('<= "3.6"', '> "3.7.0"', EMPTY, '!= "3.7.0"'),
        ('<= "3.6"', '>= "3.7.0"', EMPTY, ""),
        ('<= "3.6"', '> "3.6.2"', None, ""),
        ('<= "3.6"', '>= "3.6.2"', None, ""),
        # python_version == 3.6  # noqa: ERA001
        # (equal to python_full_version >= 3.6.0 and python_full_version < 3.7.0)
        ('== "3.6"', '< "3.5.2"', EMPTY, None),
        ('== "3.6"', '<= "3.5.2"', EMPTY, None),
        ('== "3.6"', '> "3.5.2"', '== "3.6"', '> "3.5.2"'),
        ('== "3.6"', '>= "3.5.2"', '== "3.6"', '>= "3.5.2"'),
        ('== "3.6"', '!= "3.5.2"', '== "3.6"', '!= "3.5.2"'),
        ('== "3.6"', '< "3.6.0"', EMPTY, '< "3.7"'),
        ('== "3.6"', '<= "3.6.0"', '== "3.6.0"', '< "3.7"'),
        ('== "3.6"', '> "3.6.0"', None, '>= "3.6"'),
        ('== "3.6"', '>= "3.6.0"', '== "3.6"', '>= "3.6"'),
        ('== "3.6"', '!= "3.6.0"', None, ""),
        ('== "3.6"', '< "3.6.1"', None, '< "3.7"'),
        ('== "3.6"', '<= "3.6.1"', None, '< "3.7"'),
        ('== "3.6"', '> "3.6.1"', None, '>= "3.6"'),
        ('== "3.6"', '>= "3.6.1"', None, '>= "3.6"'),
        ('== "3.6"', '!= "3.6.1"', None, ""),
        ('== "3.6"', '< "3.7.0"', '== "3.6"', '< "3.7"'),
        ('== "3.6"', '<= "3.7.0"', '== "3.6"', '<= "3.7.0"'),
        ('== "3.6"', '> "3.7.0"', EMPTY, None),
        ('== "3.6"', '>= "3.7.0"', EMPTY, '>= "3.6"'),
        ('== "3.6"', '!= "3.7.0"', '== "3.6"', '!= "3.7.0"'),
        ('== "3.6"', '<= "3.7.1"', '== "3.6"', '<= "3.7.1"'),
        ('== "3.6"', '< "3.7.1"', '== "3.6"', '< "3.7.1"'),
        ('== "3.6"', '> "3.7.1"', EMPTY, None),
        ('== "3.6"', '>= "3.7.1"', EMPTY, None),
        ('== "3.6"', '!= "3.7.1"', '== "3.6"', '!= "3.7.1"'),
        # python_version != 3.6  # noqa: ERA001
        # (equal to python_full_version < 3.6.0 or python_full_version >= 3.7.0)
        ('!= "3.6"', '< "3.5.2"', '< "3.5.2"', '!= "3.6"'),
        ('!= "3.6"', '<= "3.5.2"', '<= "3.5.2"', '!= "3.6"'),
        ('!= "3.6"', '> "3.5.2"', None, ""),
        ('!= "3.6"', '>= "3.5.2"', None, ""),
        ('!= "3.6"', '!= "3.5.2"', None, ""),
        ('!= "3.6"', '< "3.6.0"', '< "3.6"', '!= "3.6"'),
        ('!= "3.6"', '<= "3.6.0"', '< "3.6"', None),
        ('!= "3.6"', '> "3.6.0"', '>= "3.7"', '!= "3.6.0"'),
        ('!= "3.6"', '>= "3.6.0"', '>= "3.7"', ""),
        ('!= "3.6"', '!= "3.6.0"', '!= "3.6"', '!= "3.6.0"'),
        ('!= "3.6"', '< "3.6.1"', '< "3.6"', None),
        ('!= "3.6"', '<= "3.6.1"', '< "3.6"', None),
        ('!= "3.6"', '> "3.6.1"', '>= "3.7"', None),
        ('!= "3.6"', '>= "3.6.1"', '>= "3.7"', None),
        ('!= "3.6"', '!= "3.6.1"', '!= "3.6"', '!= "3.6.1"'),
        ('!= "3.6"', '< "3.7.0"', '< "3.6"', ""),
        ('!= "3.6"', '<= "3.7.0"', None, ""),
        ('!= "3.6"', '> "3.7.0"', '> "3.7.0"', '!= "3.6"'),
        ('!= "3.6"', '>= "3.7.0"', '>= "3.7"', '!= "3.6"'),
        ('!= "3.6"', '!= "3.7.0"', None, ""),
        ('!= "3.6"', '<= "3.7.1"', None, ""),
        ('!= "3.6"', '< "3.7.1"', None, ""),
        ('!= "3.6"', '> "3.7.1"', '> "3.7.1"', '!= "3.6"'),
        ('!= "3.6"', '>= "3.7.1"', '>= "3.7.1"', '!= "3.6"'),
        ('!= "3.6"', '!= "3.7.1"', None, ""),
    ],
)
def test_merging_python_version_and_python_full_version(
    python_version: str,
    python_full_version: str,
    expected_intersection_version: str,
    expected_union_version: str,
) -> None:
    m = f"python_version {python_version}"
    m2 = f"python_full_version {python_full_version}"

    def get_expected_marker(expected_version: str, op: str) -> str:
        if expected_version is None:
            expected = f"{m} {op} {m2}"
        elif expected_version in ("", EMPTY):
            expected = expected_version
        else:
            expected_marker_name = (
                "python_version"
                if expected_version.count(".") < 2
                else "python_full_version"
            )
            expected = f"{expected_marker_name} {expected_version}"
        return expected

    expected_intersection = get_expected_marker(expected_intersection_version, "and")
    expected_union = get_expected_marker(expected_union_version, "or")

    intersection = parse_marker(m).intersect(parse_marker(m2))
    assert str(intersection) == expected_intersection

    union = parse_marker(m).union(parse_marker(m2))
    assert str(union) == expected_union


@pytest.mark.parametrize("platform", ["win32", "darwin", "linux", "cygwin", "freebsd"])
def test_union_in_marker_with_not_in_marker(platform: str) -> None:
    # "darwin" contains "win", so `"win" in sys_platform` is true on macOS.
    m1 = parse_marker('"win" in sys_platform')
    m2 = parse_marker('sys_platform not in "darwin linux"')
    env = {"sys_platform": platform}

    assert m1.union(m2).validate(env) == (m1.validate(env) or m2.validate(env))


@pytest.mark.parametrize(
    ("m1", "m2", "expected"),
    [
        (
            '"win" in sys_platform',
            'sys_platform not in "darwin linux"',
            'sys_platform != "linux"',
        ),
        (
            '"bsd" not in sys_platform',
            'sys_platform not in "darwin linux"',
            "",
        ),
        (
            '"win" in sys_platform',
            'sys_platform not in "darwin win"',
            "",
        ),
        (
            '"zzz" in sys_platform',
            'sys_platform not in "darwin linux"',
            'sys_platform not in "darwin linux"',
        ),
    ],
)
def test_union_multi_constraint_with_in_and_not_in_marker(
    m1: str, m2: str, expected: str
) -> None:
    union = parse_marker(m1).union(parse_marker(m2))

    assert str(union) == expected
    for platform in ["win32", "darwin", "linux", "cygwin", "freebsd"]:
        env = {"sys_platform": platform}
        assert union.validate(env) == (
            parse_marker(m1).validate(env) or parse_marker(m2).validate(env)
        )
