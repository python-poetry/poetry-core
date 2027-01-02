from __future__ import annotations

from pathlib import Path

import pytest

from poetry.core.constraints.generic import parse_constraint as parse_generic_constraint
from poetry.core.constraints.version import parse_constraint as parse_version_constraint
from poetry.core.constraints.version import parse_marker_version_constraint
from poetry.core.packages.dependency import Dependency
from poetry.core.packages.utils.utils import convert_markers
from poetry.core.packages.utils.utils import create_nested_marker
from poetry.core.packages.utils.utils import get_python_constraint_from_marker
from poetry.core.packages.utils.utils import is_python_project
from poetry.core.packages.utils.utils import splitext
from poetry.core.version.markers import parse_marker


@pytest.mark.parametrize(
    "marker, expected",
    [
        (
            (
                'sys_platform == "win32" and python_version < "3.6" or sys_platform =='
                ' "linux" and python_version < "3.6" and python_version >= "3.3" or'
                ' sys_platform == "darwin" and python_version < "3.3"'
            ),
            {
                "python_version": [
                    [("<", "3.6")],
                    [("<", "3.6"), (">=", "3.3")],
                    [("<", "3.3")],
                ],
                "sys_platform": [
                    [("==", "win32")],
                    [("==", "linux")],
                    [("==", "darwin")],
                ],
            },
        ),
        (
            (
                'sys_platform == "win32" and python_version < "3.6" or sys_platform =='
                ' "win32" and python_version < "3.6" and python_version >= "3.3" or'
                ' sys_platform == "win32" and python_version < "3.3"'
            ),
            {"python_version": [[("<", "3.6")]], "sys_platform": [[("==", "win32")]]},
        ),
        (
            'python_version == "2.7" or python_version == "2.6"',
            {"python_version": [[(">=", "2.6"), ("<", "2.8")]]},
        ),
        (
            (
                '(python_version < "2.7" or python_full_version >= "3.0.0") and'
                ' python_full_version < "3.6.0"'
            ),
            {"python_version": [[("<", "2.7")], [(">=", "3.0.0"), ("<", "3.6.0")]]},
        ),
        (
            (
                '(python_version < "2.7" or python_full_version >= "3.0.0") and'
                ' extra == "foo"'
            ),
            {
                "extra": [[("==", "foo")]],
                "python_version": [[("<", "2.7")], [(">=", "3.0.0")]],
            },
        ),
        (
            'python_version >= "3.9" or sys_platform == "linux"',
            {
                "python_version": [[(">=", "3.9")], []],
                "sys_platform": [[], [("==", "linux")]],
            },
        ),
        (
            'python_version >= "3.9" and sys_platform == "linux"',
            {
                "python_version": [[(">=", "3.9")]],
                "sys_platform": [[("==", "linux")]],
            },
        ),
    ],
)
def test_convert_markers(
    marker: str, expected: dict[str, list[list[tuple[str, str]]]]
) -> None:
    parsed_marker = parse_marker(marker)
    converted = convert_markers(parsed_marker)
    assert converted == expected


@pytest.mark.parametrize(
    ["constraint", "expected"],
    [
        ("*", ""),
        ("==linux", 'sys_platform == "linux"'),
        ("!=win32", 'sys_platform != "win32"'),
        ("!=linux, !=win32", 'sys_platform != "linux" and sys_platform != "win32"'),
        ("==linux || ==win32", 'sys_platform == "linux" or sys_platform == "win32"'),
    ],
)
def test_create_nested_marker_base_constraint(constraint: str, expected: str) -> None:
    assert (
        create_nested_marker("sys_platform", parse_generic_constraint(constraint))
        == expected
    )


@pytest.mark.parametrize(
    ["constraint", "expected"],
    [
        ("*", ""),
        # simple version
        ("3", 'python_full_version == "3.0.0"'),
        ("3.9", 'python_full_version == "3.9.0"'),
        ("3.14rc1", 'python_full_version == "3.14.0rc1"'),
        ("3.9.0", 'python_full_version == "3.9.0"'),
        ("3.9.1", 'python_full_version == "3.9.1"'),
        ("!=3.7.0rc1", 'python_full_version != "3.7.0rc1"'),
        ("!=3.7.0.dev1", 'python_full_version != "3.7.0.dev1"'),
        ("!=3.8", 'python_full_version != "3.8.0"'),
        ("!=3.8rc1", 'python_full_version != "3.8.0rc1"'),
        ("!=3.8.0", 'python_full_version != "3.8.0"'),
        (
            ">=3.7,!=3.8",
            (
                '(python_version >= "3.7" and python_version < "3.8")'
                ' or (python_full_version > "3.8.0")'
            ),
        ),
        (
            ">=3.7,!=3.8,<3.10",
            (
                '(python_version >= "3.7" and python_version < "3.8")'
                ' or (python_full_version > "3.8.0" and python_version < "3.10")'
            ),
        ),
        # min
        (">=3", 'python_version >= "3"'),
        (">=3.9", 'python_version >= "3.9"'),
        (">=3.9.0", 'python_full_version >= "3.9.0"'),
        (">=3.9.1", 'python_full_version >= "3.9.1"'),
        (">3", 'python_full_version > "3.0.0"'),
        (">3.9", 'python_full_version > "3.9.0"'),
        (">3.9.0", 'python_full_version > "3.9.0"'),
        (">3.9.1", 'python_full_version > "3.9.1"'),
        (">3.14rc1", 'python_full_version > "3.14.0rc1"'),
        (">3.14.0rc1", 'python_full_version > "3.14.0rc1"'),
        # max
        ("<3", 'python_version < "3"'),
        ("<3.9", 'python_version < "3.9"'),
        ("<3.9.0", 'python_full_version < "3.9.0"'),
        ("<3.9.1", 'python_full_version < "3.9.1"'),
        ("<=3", 'python_full_version <= "3.0.0"'),
        ("<=3.9", 'python_full_version <= "3.9.0"'),
        ("<=3.9.0", 'python_full_version <= "3.9.0"'),
        ("<=3.9.1", 'python_full_version <= "3.9.1"'),
        ("<=3.14rc1", 'python_full_version <= "3.14.0rc1"'),
        # min and max
        (">=3.7, <3.9", 'python_version >= "3.7" and python_version < "3.9"'),
        (">=3.7, <=3.9", 'python_version >= "3.7" and python_full_version <= "3.9.0"'),
        (">3.7, <3.9", 'python_full_version > "3.7.0" and python_version < "3.9"'),
        (
            ">3.7, <=3.9",
            'python_full_version > "3.7.0" and python_full_version <= "3.9.0"',
        ),
        # union
        ("<3.7 || >=3.8", '(python_version < "3.7") or (python_version >= "3.8")'),
        (
            ">=3.7,<3.8 || >=3.9,<=3.10",
            (
                '(python_version >= "3.7" and python_version < "3.8")'
                ' or (python_version >= "3.9" and python_full_version <= "3.10.0")'
            ),
        ),
        # wildcard
        ("3.*", 'python_version >= "3" and python_version < "4"'),
        ("3.9.*", 'python_version >= "3.9" and python_version < "3.10"'),
        ("3.*,>=3.9", 'python_version >= "3.9" and python_version < "4"'),
        ("3.*,>=3.9.0", 'python_full_version >= "3.9.0" and python_version < "4"'),
        ("3.*,>=3.9.1", 'python_full_version >= "3.9.1" and python_version < "4"'),
    ],
)
def test_create_nested_marker_version_constraint(
    constraint: str,
    expected: str,
) -> None:
    assert (
        create_nested_marker("python_version", parse_version_constraint(constraint))
        == expected
    )


def test_python_exclusion_preserves_later_patch_releases() -> None:
    constraint = parse_version_constraint(">=3.7,!=3.8")
    marker = parse_marker(create_nested_marker("python_version", constraint))
    assert not marker.validate(
        {"python_version": "3.8", "python_full_version": "3.8.0"}
    )
    assert marker.validate({"python_version": "3.8", "python_full_version": "3.8.1"})


@pytest.mark.parametrize(
    ["marker", "constraint"],
    [
        # ==
        ('python_version == "3.6"', "~3.6"),
        ('python_version == "3.6.*"', "==3.6.*"),
        ('python_version == "3.6.* "', "==3.6.*"),
        ('python_version == "3"', ">=3.0,<3.1"),
        ('python_version == "3.*"', ">=3,<4"),
        # !=
        ('python_version != "3.6"', "!=3.6.*"),
        ('python_version != "3.6.*"', "!=3.6.*"),
        ('python_version != "3.6.* "', "!=3.6.*"),
        # <, <=, >, >= precision 1
        ('python_version < "3"', "<3"),
        ('python_version <= "3"', "<3.1"),
        ('python_version > "3"', ">=3.1"),
        ('python_version >= "3"', ">=3"),
        # <, <=, >, >= precision 2
        ('python_version < "3.6"', "<3.6"),
        ('python_version <= "3.6"', "<3.7"),
        ('python_version > "3.6"', ">=3.7"),
        ('python_version >= "3.6"', ">=3.6"),
        # in, not in
        ('python_version in "2.7, 3.6"', ">=2.7.0,<2.8.0 || >=3.6.0,<3.7.0"),
        ('python_version in "2.7, 3.6.2"', ">=2.7.0,<2.8.0 || 3.6.2"),
        ('python_version not in "2.7, 3.6"', "<2.7.0 || >=2.8.0,<3.6.0 || >=3.7.0"),
        ('python_version not in "2.7, 3.6.2"', "<2.7.0 || >=2.8.0,!=3.6.2"),
        (
            'python_version in "3.6, 3.7" and python_full_version >= "3.6.1"',
            ">=3.6.1,<3.8",
        ),
        (
            'python_version in "3.6, 3.7, 3.8" and python_version in "3.7, 3.8, 3.9"',
            ">=3.7,<3.9",
        ),
        # and
        ('python_version >= "3.8" and python_version != "3.8"', ">=3.9"),
        ('python_version >= "3.6" and python_full_version < "4.0"', ">=3.6, <4.0"),
        (
            'python_full_version >= "3.6.1" and python_full_version < "4.0.0"',
            ">=3.6.1, <4.0.0",
        ),
        # or
        ('python_version < "3.6" or python_version >= "3.9"', "<3.6 || >=3.9"),
        # and or
        (
            (
                'python_version >= "3.7" and python_version < "3.8" or python_version'
                ' >= "3.9" and python_version < "3.10"'
            ),
            ">=3.7,<3.8 || >=3.9,<3.10",
        ),
        (
            (
                '(python_version < "2.7" or python_full_version >= "3.0.0") and'
                ' python_full_version < "3.6.0"'
            ),
            "<2.7 || >=3.0,<3.6",
        ),
        # no python_version
        ('sys_platform == "linux"', "*"),
        ('sys_platform != "linux" and sys_platform != "win32"', "*"),
        ('sys_platform == "linux" or sys_platform == "win32"', "*"),
        # no relevant python_version
        ('python_version >= "3.9" or sys_platform == "linux"', "*"),
        # relevant python_version
        ('python_version >= "3.9" and sys_platform == "linux"', ">=3.9"),
        # exclude specific version
        (
            'python_version >= "3.5" and python_full_version != "3.7.6"',
            ">=3.5,!=3.7.6",
        ),
        # Full exact version
        (
            'python_full_version == "3.6.1"',
            "3.6.1",
        ),
    ],
)
def test_get_python_constraint_from_marker(marker: str, constraint: str) -> None:
    marker_parsed = parse_marker(marker)
    constraint_parsed = parse_marker_version_constraint(constraint)
    assert get_python_constraint_from_marker(marker_parsed) == constraint_parsed


@pytest.mark.parametrize("with_alternative", [False, True])
def test_python_version_in_lists_with_no_common_version(with_alternative: bool) -> None:
    # Each pair of lists overlaps, but no version appears in all three.
    expression = (
        'python_version in "3.6, 3.7, 3.8, 3.9"'
        ' and python_version in "3.6, 3.7, 3.10, 3.11"'
        ' and python_version in "3.8, 3.9, 3.10, 3.11"'
    )
    if with_alternative:
        expression += ' or python_version == "3.12"'

    marker = parse_marker(expression)
    constraint = get_python_constraint_from_marker(marker)
    if with_alternative:
        assert constraint == parse_marker_version_constraint("3.12.*")
    else:
        assert constraint.is_empty()

    dependency = Dependency("demo", "*")
    dependency.marker = marker
    assert dependency.python_constraint == constraint


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("demo", ("demo", "")),
        ("demo.whl", ("demo", ".whl")),
        (".env", (".env", "")),
        ("demo-1.0.0.tar", ("demo-1.0.0", ".tar")),
        ("demo-1.0.0.tar.gz", ("demo-1.0.0", ".tar.gz")),
        ("demo-1.0.0.tar.bz2", ("demo-1.0.0", ".tar.bz2")),
        ("demo-1.0.0.TAR.GZ", ("demo-1.0.0", ".TAR.GZ")),
        ("dist/demo-1.0.0.tar.gz", ("dist/demo-1.0.0", ".tar.gz")),
        (Path("demo-1.0.0.tar.gz"), ("demo-1.0.0", ".tar.gz")),
        (Path("dist/demo-1.0.0.tar.gz"), (str(Path("dist/demo-1.0.0")), ".tar.gz")),
    ],
)
@pytest.mark.parametrize("is_filename", [False, True])
def test_splitext(
    path: str | Path, expected: tuple[str, str], is_filename: bool
) -> None:
    if is_filename is True and "/" in Path(path).as_posix():
        pytest.skip(reason="Not a filename")
    assert splitext(path) == expected


@pytest.mark.parametrize(
    ("fixture", "result"),
    [
        ("simple_project", True),
        ("project_with_setup_cfg_only", True),
        ("project_with_setup", True),
        ("project_with_pep517_non_poetry", True),
        ("project_without_pep517", False),
        ("does_not_exist", False),
    ],
)
def test_is_python_project(fixture: str, result: bool) -> None:
    path = Path(__file__).parent.parent.parent / "fixtures" / fixture
    assert is_python_project(path) == result
