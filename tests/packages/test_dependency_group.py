from __future__ import annotations

from pathlib import Path

import pytest

from packaging.utils import canonicalize_name

from poetry.core.packages.dependency import Dependency
from poetry.core.packages.dependency_group import DependencyGroup
from poetry.core.packages.directory_dependency import DirectoryDependency
from poetry.core.packages.vcs_dependency import VCSDependency


def create_dependency(
    name: str,
    constraint: str = "*",
    *,
    optional: bool = False,
    extras: tuple[str, ...] = (),
    in_extras: tuple[str, ...] = (),
    allows_prereleases: bool | None = None,
    develop: bool = False,
    source_name: str | None = None,
    marker: str | None = None,
) -> Dependency:
    dep = Dependency(
        name=name,
        constraint=constraint,
        optional=optional,
        extras=extras,
        allows_prereleases=allows_prereleases,
    )
    if in_extras:
        dep._optional = True
        dep._in_extras = [canonicalize_name(extra) for extra in in_extras]
    if develop:
        dep._develop = develop
    if source_name:
        dep.source_name = source_name
    if marker:
        dep.marker = marker
    return dep


@pytest.mark.parametrize("mixed_dynamic", [False, True])
@pytest.mark.parametrize(
    (
        "dependencies",
        "poetry_dependencies",
        "expected_dependencies",
    ),
    [
        ({Dependency("foo", "*", optional=True)}, set(), {"foo"}),
        (set(), {Dependency("bar", "*")}, {"bar"}),
        (set(), {Dependency("bar", "*", optional=True)}, {"bar"}),
        ({Dependency("foo", "*")}, {Dependency("bar", "*")}, {"foo"}),
        (
            {Dependency("foo", "*", optional=True)},
            {Dependency("bar", "*")},
            ({"foo"}, {"foo", "bar"}),
        ),
        (
            {Dependency("foo", "*")},
            {Dependency("bar", "*", optional=True)},
            ({"foo"}, {"foo", "bar"}),
        ),
        (
            {
                Dependency("foo", "*", optional=True),
                Dependency("baz", "*", optional=True),
            },
            {Dependency("bar", "*")},
            ({"foo", "baz"}, {"foo", "bar", "baz"}),
        ),
        (
            {
                Dependency("foo", "*", optional=True),
                Dependency("baz", "*", optional=False),
            },
            {Dependency("bar", "*")},
            {"foo", "baz"},
        ),
        (
            {Dependency("foo", "*", optional=True)},
            {Dependency("bar", "*"), Dependency("baz", "*", optional=True)},
            ({"foo"}, {"foo", "bar"}),
        ),
    ],
)
def test_dependencies(
    dependencies: set[Dependency],
    poetry_dependencies: set[Dependency],
    mixed_dynamic: bool,
    expected_dependencies: set[str] | tuple[set[str], set[str]],
) -> None:
    group = DependencyGroup(name="group", mixed_dynamic=mixed_dynamic)
    group._dependencies = list(dependencies)
    group._poetry_dependencies = list(poetry_dependencies)

    if isinstance(expected_dependencies, tuple):
        expected_dependencies = (
            expected_dependencies[1] if mixed_dynamic else expected_dependencies[0]
        )
    assert {d.name for d in group.dependencies} == expected_dependencies


@pytest.mark.parametrize(
    (
        "initial_dependencies",
        "initial_poetry_dependencies",
        "expected_dependencies",
        "expected_poetry_dependencies",
    ),
    [
        (set(), set(), {"new"}, set()),
        ({"foo"}, set(), {"foo", "new"}, set()),
        (set(), {"bar"}, set(), {"bar", "new"}),
        ({"foo"}, {"bar"}, {"foo", "new"}, {"bar"}),
    ],
)
def test_add_dependency_adds_to_correct_list(
    initial_dependencies: set[str],
    initial_poetry_dependencies: set[str],
    expected_dependencies: set[str],
    expected_poetry_dependencies: set[str],
) -> None:
    group = DependencyGroup(name="group")
    group._dependencies = [
        Dependency(name=name, constraint="*") for name in initial_dependencies
    ]
    group._poetry_dependencies = [
        Dependency(name=name, constraint="*") for name in initial_poetry_dependencies
    ]

    group.add_dependency(Dependency(name="new", constraint="*"))

    assert {d.name for d in group._dependencies} == expected_dependencies
    assert {d.name for d in group._poetry_dependencies} == expected_poetry_dependencies


def test_remove_dependency_removes_from_both_lists() -> None:
    group = DependencyGroup(name="group")
    group.add_dependency(Dependency(name="foo", constraint="*"))
    group.add_dependency(Dependency(name="bar", constraint="*"))
    group.add_dependency(Dependency(name="foo", constraint="*"))
    group.add_poetry_dependency(Dependency(name="baz", constraint="*"))
    group.add_poetry_dependency(Dependency(name="foo", constraint="*"))

    group.remove_dependency("foo")

    assert {d.name for d in group._dependencies} == {"bar"}
    assert {d.name for d in group._poetry_dependencies} == {"baz"}


def test_remove_dependency_does_not_leak_included_group_deps() -> None:
    """Removing a dep must not copy included-group deps into _dependencies."""
    main = DependencyGroup(name="main")
    main.add_dependency(Dependency(name="flask", constraint="*"))

    extras = DependencyGroup(name="extras")
    extras.add_dependency(Dependency(name="requests", constraint="*"))
    main.include_dependency_group(extras)

    # Before removal: flask from _dependencies, requests from included group
    assert [d.name for d in main.dependencies] == ["flask", "requests"]

    # Remove a dep that doesn't exist — should be a no-op
    main.remove_dependency("nonexistent")

    # Nothing changed.
    assert [d.name for d in main.dependencies] == ["flask", "requests"]
    assert [d.name for d in main._dependencies] == ["flask"]

    # Also verify removing an actual dep still works correctly
    main.remove_dependency("flask")
    assert [d.name for d in main.dependencies] == ["requests"]
    assert main._dependencies == []


@pytest.mark.parametrize("mixed_dynamic", [False, True])
@pytest.mark.parametrize(
    (
        "dependencies",
        "poetry_dependencies",
        "expected_dependencies",
    ),
    [
        ([Dependency.create_from_pep_508("foo")], [], [create_dependency("foo")]),
        ([], [Dependency.create_from_pep_508("bar")], [create_dependency("bar")]),
        (
            [create_dependency("foo")],
            [create_dependency("bar")],
            [create_dependency("foo")],
        ),
        (
            [create_dependency("foo", in_extras=("extra1",))],
            [create_dependency("bar")],
            (
                [create_dependency("foo", in_extras=("extra1",))],
                [
                    create_dependency("foo", in_extras=("extra1",)),
                    create_dependency("bar"),
                ],
            ),
        ),
        (
            [create_dependency("foo")],
            [create_dependency("bar", in_extras=("extra1",))],
            (
                [create_dependency("foo")],
                [
                    create_dependency("foo"),
                    create_dependency("bar", in_extras=("extra1",)),
                ],
            ),
        ),
        # refine constraint
        (
            [Dependency.create_from_pep_508("foo>=1")],
            [create_dependency("foo", "<2")],
            [create_dependency("foo", ">=1,<2")],
        ),
        # refine constraint + other dependency
        (
            [
                Dependency.create_from_pep_508("foo>=1"),
                Dependency.create_from_pep_508("bar>=2"),
            ],
            [create_dependency("foo", "<2")],
            [create_dependency("foo", ">=1,<2"), create_dependency("bar", ">=2")],
        ),
        # refine constraint depending on marker
        (
            [Dependency.create_from_pep_508("foo>=1")],
            [create_dependency("foo", "<2", marker="sys_platform == 'win32'")],
            [create_dependency("foo", ">=1,<2", marker="sys_platform == 'win32'")],
        ),
        # allow pre-releases
        (
            [Dependency.create_from_pep_508("foo>=1")],
            [create_dependency("foo", allows_prereleases=True)],
            [create_dependency("foo", ">=1", allows_prereleases=True)],
        ),
        (
            [Dependency.create_from_pep_508("foo>=1")],
            [create_dependency("foo", allows_prereleases=False)],
            [create_dependency("foo", ">=1", allows_prereleases=False)],
        ),
        # directory dependency - develop
        (
            [DirectoryDependency("foo", Path("path/to/foo"))],
            [create_dependency("foo", develop=True)],
            [DirectoryDependency("foo", Path("path/to/foo"), develop=True)],
        ),
        # directory dependency - develop (full spec)
        (
            [DirectoryDependency("foo", Path("path/to/foo"))],
            [DirectoryDependency("foo", Path("path/to/foo"), develop=True)],
            [DirectoryDependency("foo", Path("path/to/foo"), develop=True)],
        ),
        # vcs dependency - develop
        (
            [VCSDependency("foo", "git", "https://example.org/foo")],
            [create_dependency("foo", develop=True)],
            [VCSDependency("foo", "git", "https://example.org/foo", develop=True)],
        ),
        # vcs dependency - develop (full spec)
        (
            [VCSDependency("foo", "git", "https://example.org/foo")],
            [VCSDependency("foo", "git", "https://example.org/foo", develop=True)],
            [VCSDependency("foo", "git", "https://example.org/foo", develop=True)],
        ),
        # replace with directory dependency
        (
            [Dependency.create_from_pep_508("foo>=1")],
            [DirectoryDependency("foo", Path("path/to/foo"), develop=True)],
            [DirectoryDependency("foo", Path("path/to/foo"), develop=True)],
        ),
        # source
        (
            [Dependency.create_from_pep_508("foo>=1")],
            [create_dependency("foo", source_name="src")],
            [create_dependency("foo", ">=1", source_name="src")],
        ),
        # different sources depending on marker
        (
            [Dependency.create_from_pep_508("foo>=1")],
            [
                create_dependency(
                    "foo", source_name="src1", marker="sys_platform == 'win32'"
                ),
                create_dependency(
                    "foo", source_name="src2", marker="sys_platform == 'linux'"
                ),
            ],
            [
                create_dependency(
                    "foo", ">=1", source_name="src1", marker="sys_platform == 'win32'"
                ),
                create_dependency(
                    "foo", ">=1", source_name="src2", marker="sys_platform == 'linux'"
                ),
            ],
        ),
        # pairwise different sources depending on marker
        (
            [
                Dependency.create_from_pep_508("foo>=1; sys_platform == 'win32'"),
                Dependency.create_from_pep_508("foo>=1.1; sys_platform == 'linux'"),
            ],
            [
                create_dependency(
                    "foo", source_name="src1", marker="sys_platform == 'win32'"
                ),
                create_dependency(
                    "foo", source_name="src2", marker="sys_platform == 'linux'"
                ),
            ],
            [
                create_dependency(
                    "foo", ">=1", source_name="src1", marker="sys_platform == 'win32'"
                ),
                create_dependency(
                    "foo", ">=1.1", source_name="src2", marker="sys_platform == 'linux'"
                ),
            ],
        ),
        # enrich only one with source
        (
            [
                Dependency.create_from_pep_508("foo>=1; sys_platform == 'win32'"),
                Dependency.create_from_pep_508("foo>=1.1; sys_platform == 'linux'"),
            ],
            [
                create_dependency(
                    "foo", source_name="src1", marker="sys_platform == 'win32'"
                ),
            ],
            [
                create_dependency(
                    "foo", ">=1", source_name="src1", marker="sys_platform == 'win32'"
                ),
                create_dependency("foo", ">=1.1", marker="sys_platform == 'linux'"),
            ],
        ),
        # extras
        (
            [Dependency.create_from_pep_508("foo[extra1,extra2]")],
            [create_dependency("foo", source_name="src")],
            [create_dependency("foo", source_name="src", extras=("extra1", "extra2"))],
        ),
        (
            [Dependency.create_from_pep_508("foo;extra=='extra1'")],
            [create_dependency("foo", source_name="src", optional=True)],
            [create_dependency("foo", source_name="src", marker="extra == 'extra1'")],
        ),
        (
            [Dependency.create_from_pep_508("foo;extra=='extra1'")],
            [create_dependency("foo", source_name="src")],
            (
                [
                    create_dependency(
                        "foo", source_name="src", marker="extra == 'extra1'"
                    )
                ],
                [
                    create_dependency(
                        "foo", source_name="src", marker="extra == 'extra1'"
                    ),
                    create_dependency("foo", source_name="src"),
                ],
            ),
        ),
        # extras - special
        # root extras do not have an extra marker, they just have set _in_extras!
        (
            [
                create_dependency(
                    "foo", source_name="src", optional=True, in_extras=("extra1",)
                )
            ],
            [create_dependency("foo", source_name="src", optional=True)],
            [
                create_dependency(
                    "foo", source_name="src", optional=True, in_extras=("extra1",)
                )
            ],
        ),
        (
            [
                create_dependency(
                    "foo", source_name="src", optional=True, in_extras=("extra1",)
                )
            ],
            [create_dependency("foo", source_name="src")],
            (
                [
                    create_dependency(
                        "foo", source_name="src", optional=True, in_extras=("extra1",)
                    )
                ],
                [
                    create_dependency(
                        "foo", source_name="src", optional=True, in_extras=("extra1",)
                    ),
                    create_dependency("foo", source_name="src"),
                ],
            ),
        ),
        (
            [
                Dependency.create_from_pep_508("foo;extra!='extra1'"),
                create_dependency("foo", in_extras=("extra1",)),
            ],
            [
                create_dependency("foo", marker="extra!='extra1'", source_name="src1"),
                create_dependency("foo", marker="extra=='extra1'", source_name="src2"),
            ],
            [
                create_dependency("foo", source_name="src1", marker="extra!='extra1'"),
                create_dependency("foo", source_name="src2", in_extras=("extra1",)),
            ],
        ),
        (
            [
                Dependency.create_from_pep_508(
                    "foo;extra!='extra1' and extra!='extra2'"
                ),
                create_dependency("foo", in_extras=("extra1", "extra2")),
            ],
            [
                create_dependency(
                    "foo",
                    marker="extra!='extra1' and extra!='extra2'",
                    source_name="src1",
                ),
                create_dependency(
                    "foo",
                    marker="extra=='extra1' or extra=='extra2'",
                    source_name="src2",
                ),
            ],
            [
                create_dependency(
                    "foo",
                    source_name="src1",
                    marker="extra!='extra1' and extra!='extra2'",
                ),
                create_dependency(
                    "foo", source_name="src2", in_extras=("extra1", "extra2")
                ),
            ],
        ),
        (
            [
                create_dependency(
                    "foo", marker="extra!='extra2'", in_extras=("extra1",)
                ),
                create_dependency(
                    "foo", marker="extra!='extra1'", in_extras=("extra2",)
                ),
            ],
            [
                create_dependency(
                    "foo",
                    marker="extra!='extra2' and extra=='extra1'",
                    source_name="src1",
                ),
                create_dependency(
                    "foo",
                    marker="extra!='extra1' and extra=='extra2'",
                    source_name="src2",
                ),
            ],
            [
                create_dependency(
                    "foo",
                    source_name="src1",
                    marker="extra!='extra2'",
                    in_extras=("extra1",),
                ),
                create_dependency(
                    "foo",
                    source_name="src2",
                    marker="extra!='extra1'",
                    in_extras=("extra2",),
                ),
            ],
        ),
    ],
)
def test_dependencies_for_locking(
    dependencies: list[Dependency],
    poetry_dependencies: list[Dependency],
    mixed_dynamic: bool,
    expected_dependencies: list[Dependency] | tuple[list[Dependency], list[Dependency]],
) -> None:
    group = DependencyGroup(name="group", mixed_dynamic=mixed_dynamic)
    group._dependencies = dependencies
    group._poetry_dependencies = poetry_dependencies

    if isinstance(expected_dependencies, tuple):
        expected_dependencies = (
            expected_dependencies[1] if mixed_dynamic else expected_dependencies[0]
        )

    assert group.dependencies_for_locking == expected_dependencies
    # explicitly check attributes that are not considered in __eq__
    assert [d.allows_prereleases() for d in group.dependencies_for_locking] == [
        d.allows_prereleases() for d in expected_dependencies
    ]
    assert [d.source_name for d in group.dependencies_for_locking] == [
        d.source_name for d in expected_dependencies
    ]
    assert [d.marker for d in group.dependencies_for_locking] == [
        d.marker for d in expected_dependencies
    ]
    assert [d._develop for d in group.dependencies_for_locking] == [
        d._develop for d in expected_dependencies
    ]
    assert [d.in_extras for d in group.dependencies_for_locking] == [
        d.in_extras for d in expected_dependencies
    ]
    assert [d.is_optional() for d in group.dependencies_for_locking] == [
        d.is_optional() for d in expected_dependencies
    ]


@pytest.mark.parametrize(
    (
        "dependencies",
        "poetry_dependencies",
    ),
    [
        (
            [Dependency.create_from_pep_508("foo>=1")],
            [create_dependency("foo", "<1")],
        ),
        (
            [DirectoryDependency("foo", Path("path/to/foo"))],
            [VCSDependency("foo", "git", "https://example.org/foo")],
        ),
    ],
)
def test_dependencies_for_locking_failure(
    dependencies: list[Dependency],
    poetry_dependencies: list[Dependency],
) -> None:
    group = DependencyGroup(name="group")
    group._dependencies = dependencies
    group._poetry_dependencies = poetry_dependencies

    with pytest.raises(ValueError):
        _ = group.dependencies_for_locking


@pytest.mark.parametrize(
    ["pretty_name", "canonicalized_name"],
    [
        ("Group", "group"),
        ("foo_bar", "foo-bar"),
        ("Foo-Bar", "foo-bar"),
    ],
)
def test_dependency_group_use_canonicalize_name(
    pretty_name: str, canonicalized_name: str
) -> None:
    group = DependencyGroup(pretty_name)
    assert group.name == canonicalized_name
    assert group.pretty_name == pretty_name


def test_include_dependency_groups() -> None:
    group = DependencyGroup(name="group")
    group.add_poetry_dependency(
        Dependency(name="foo", constraint="*", groups=["group"])
    )

    group_2 = DependencyGroup(name="group2")
    group_2.add_poetry_dependency(
        Dependency(name="bar", constraint="*", groups=["group2"])
    )

    # This will resolve to a more precise constraint in dependencies_for_locking.
    group_3 = DependencyGroup(name="group3")
    group_3._dependencies = [Dependency(name="baz", constraint="<2", groups=["group3"])]
    group_3._poetry_dependencies = [
        Dependency(name="baz", constraint=">=1", groups=["group3"])
    ]

    group.include_dependency_group(group_2)
    group.include_dependency_group(group_3)

    assert [dep.name for dep in group.dependencies] == ["foo", "bar", "baz"]
    assert [dep.name for dep in group.dependencies_for_locking] == ["foo", "bar", "baz"]
    assert [dep.pretty_constraint for dep in group.dependencies] == ["*", "*", "<2"]
    assert [dep.pretty_constraint for dep in group.dependencies_for_locking] == [
        "*",
        "*",
        ">=1,<2",
    ]
    for dep in group.dependencies:
        assert dep.groups == {"group"}

    assert [dep.name for dep in group_2.dependencies] == ["bar"]
    assert [dep.name for dep in group_2.dependencies_for_locking] == ["bar"]
    for dep in group_2.dependencies:
        assert dep.groups == {"group2"}

    assert [dep.name for dep in group_3.dependencies] == ["baz"]
    assert [dep.name for dep in group_3.dependencies_for_locking] == ["baz"]
    assert [dep.pretty_constraint for dep in group_3.dependencies] == ["<2"]
    assert [dep.pretty_constraint for dep in group_3.dependencies_for_locking] == [
        ">=1,<2"
    ]
    for dep in group_3.dependencies:
        assert dep.groups == {"group3"}


def test_include_dependency_groups_with_enrichment_does_not_duplicate() -> None:
    group = DependencyGroup(name="group")
    group.add_dependency(Dependency(name="foo", constraint=">=1", groups=["group"]))
    group.add_poetry_dependency(
        create_dependency("foo", "<2", source_name="outer-src").with_groups(["group"])
    )

    group_2 = DependencyGroup(name="group2")
    group_2.add_dependency(Dependency(name="bar", constraint=">=1", groups=["group2"]))
    group_2.add_poetry_dependency(
        create_dependency("bar", "<2", source_name="inner-src").with_groups(["group2"])
    )

    # Same package name as outer poetry enrichment with an incompatible constraint:
    # outer enrichment must not touch included group dependencies.
    group_3 = DependencyGroup(name="group3")
    group_3.add_dependency(Dependency(name="foo", constraint=">=3", groups=["group3"]))

    group.include_dependency_group(group_2)
    group.include_dependency_group(group_3)

    assert [
        (d.name, d.pretty_constraint, d.source_name) for d in group.dependencies
    ] == [
        ("foo", ">=1", None),
        ("bar", ">=1", None),
        ("foo", ">=3", None),
    ]
    assert [
        (d.name, d.pretty_constraint, d.source_name)
        for d in group.dependencies_for_locking
    ] == [
        ("foo", ">=1,<2", "outer-src"),
        ("bar", ">=1,<2", "inner-src"),
        ("foo", ">=3", None),
    ]
    assert all(d.groups == {"group"} for d in group.dependencies_for_locking)


def test_include_dependency_groups_mixed_dynamic_dependencies_for_locking() -> None:
    group = DependencyGroup(name="main", mixed_dynamic=True)
    group.add_dependency(
        create_dependency("foo", ">=1", in_extras=("extra1",)).with_groups(["main"])
    )
    group.add_poetry_dependency(
        create_dependency("bar", ">=2", source_name="src").with_groups(["main"])
    )

    included = DependencyGroup(name="included")
    included.add_dependency(
        Dependency(name="baz", constraint=">=1", groups=["included"])
    )
    included.add_poetry_dependency(
        create_dependency("baz", "<2", source_name="inner-src").with_groups(
            ["included"]
        )
    )
    group.include_dependency_group(included)

    assert [
        (d.name, d.pretty_constraint, d.source_name) for d in group.dependencies
    ] == [
        ("foo", ">=1", None),
        ("bar", ">=2", "src"),
        ("baz", ">=1", None),
    ]
    assert [
        (d.name, d.pretty_constraint, d.source_name)
        for d in group.dependencies_for_locking
    ] == [
        ("foo", ">=1", None),
        ("bar", ">=2", "src"),
        ("baz", ">=1,<2", "inner-src"),
    ]
    assert all(d.groups == {"main"} for d in group.dependencies_for_locking)


def test_include_empty_dependency_group() -> None:
    group_main = DependencyGroup(name="group")
    group_main.add_poetry_dependency(
        Dependency(name="foo", constraint="*", groups=["group"])
    )

    empty_group = DependencyGroup(name="empty")
    # Include empty dependency group
    group_main.include_dependency_group(empty_group)

    # Assert that including an empty group does not affect group_main's dependencies.
    assert [dep.name for dep in group_main.dependencies] == ["foo"]
    assert [dep.name for dep in group_main.dependencies_for_locking] == ["foo"]


@pytest.mark.parametrize("group_name", ["group_2", "Group-2", "group-2"])
def test_include_dependency_group_raise_if_including_itself(group_name: str) -> None:
    group = DependencyGroup(name="group-2")
    group.add_poetry_dependency(
        Dependency(name="foo", constraint="*", groups=["group"])
    )

    with pytest.raises(
        ValueError, match="Cannot include the dependency group to itself"
    ):
        group.include_dependency_group(DependencyGroup(name=group_name))


@pytest.mark.parametrize("group_name", ["group_2", "Group-2", "group-2"])
def test_include_dependency_group_raise_if_already_included(group_name: str) -> None:
    group = DependencyGroup(name="group")
    group.add_poetry_dependency(
        Dependency(name="foo", constraint="*", groups=["group"])
    )

    group_2 = DependencyGroup(name="group_2")
    group_2.add_poetry_dependency(
        Dependency(name="bar", constraint="*", groups=["group2"])
    )

    group.include_dependency_group(group_2)

    group_3 = DependencyGroup(name=group_name)
    group_3.add_poetry_dependency(
        Dependency(name="bar", constraint="*", groups=["group2"])
    )

    with pytest.raises(
        ValueError, match=f"Dependency group {group_name} is already included"
    ):
        group.include_dependency_group(group_3)


def test_dependency_group_inequality() -> None:
    a = DependencyGroup(name="test")
    a.add_dependency(Dependency(name="dep1", constraint="*"))

    b = DependencyGroup(name="test")
    b.add_dependency(Dependency(name="dep1", constraint="*"))
    extras = DependencyGroup(name="extras")
    extras.add_dependency(Dependency(name="dep2", constraint="*"))
    b.include_dependency_group(extras)

    assert a != b
    assert b != a
