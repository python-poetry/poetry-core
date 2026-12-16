from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from packaging.licenses import canonicalize_license_expression

from poetry.core.masonry.metadata import Metadata
from poetry.core.packages.project_package import ProjectPackage
from poetry.core.spdx.helpers import license_by_id


if TYPE_CHECKING:
    from pytest_mock import MockerFixture


@pytest.fixture
def package(tmp_path: Path) -> ProjectPackage:
    package = ProjectPackage("foo", "1.0")
    package.root_dir = tmp_path
    return package


@pytest.fixture
def default_license_files(tmp_path: Path) -> tuple[str, ...]:
    # everything that is covered by our default handling
    license_files = (
        "AUTHORS",
        "AUTHORS1",
        "COPYING",
        "COPYING1",
        "LICENCE",
        "LICENCE1",
        "LICENSE",
        "LICENSE1",
        "LICENSES/FILE1",
        "LICENSES/FILE2",
        "LICENSES/sub/FILE",
        "NOTICE",
        "NOTICE1",
    )
    for file in license_files:
        path = tmp_path / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()

        # subdirectory that should not be covered
        path = tmp_path / "sub" / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()

    # a directory which should not be covered
    (tmp_path / "LICENSE2").mkdir()

    return license_files


@pytest.mark.parametrize(
    ("requires_python", "python", "expected"),
    [
        (">=3.8", None, ">=3.8"),
        (None, "^3.8", ">=3.8,<4.0"),
        (">=3.8", "^3.8", ">=3.8"),
    ],
)
def test_from_package_requires_python(
    package: ProjectPackage,
    requires_python: str | None,
    python: str | None,
    expected: str,
) -> None:
    if requires_python:
        package.requires_python = requires_python
    if python:
        package.python_versions = python

    meta = Metadata.from_package(package)

    assert meta.requires_python == expected


def test_from_package_requires_python_union_beyond_known_series(
    package: ProjectPackage,
) -> None:
    package.python_versions = "4.0 || 4.1"

    meta = Metadata.from_package(package)

    assert meta.requires_python is not None
    assert meta.requires_python.startswith(">=4.0")
    assert "||" not in meta.requires_python


@pytest.mark.parametrize(
    "license",
    [None, "MIT", "Apache-2.0 OR BSD-2-Clause", "LicenseRef-MyProprietaryLicense"],
)
def test_from_package_license_expression(
    package: ProjectPackage, license: str | None
) -> None:
    if license:
        package.license_expression = canonicalize_license_expression(license)

    metadata = Metadata.from_package(package)

    assert metadata.license_expression == license
    assert metadata.license is None


def test_from_package_license(package: ProjectPackage) -> None:
    package.license = license_by_id("MIT")

    metadata = Metadata.from_package(package)

    assert metadata.license_expression is None
    assert metadata.license == "MIT"


def test_from_package_license_files_not_set_no_files(package: ProjectPackage) -> None:
    package.license_files = None

    metadata = Metadata.from_package(package)

    assert metadata.license_files == ()


def test_from_package_license_files_not_set_default_files(
    package: ProjectPackage, default_license_files: tuple[str, ...]
) -> None:
    package.license_files = None

    metadata = Metadata.from_package(package)

    assert metadata.license_files == default_license_files


def test_from_package_license_files_explicitly_no_files(
    package: ProjectPackage, default_license_files: tuple[str, ...]
) -> None:
    package.license_files = ()

    metadata = Metadata.from_package(package)

    assert metadata.license_files == ()


def test_from_package_license_files_path(package: ProjectPackage) -> None:
    package.license_files = Path("sub", "LICENSE")
    assert package.root_dir
    (package.root_dir / package.license_files).parent.mkdir()
    (package.root_dir / package.license_files).touch()

    metadata = Metadata.from_package(package)

    assert metadata.license_files == ("sub/LICENSE",)


def test_from_package_license_files_path_and_default_files(
    package: ProjectPackage, default_license_files: tuple[str, ...]
) -> None:
    package.license_files = Path("sub", "LICENSE")

    metadata = Metadata.from_package(package)

    assert metadata.license_files == (*default_license_files, "sub/LICENSE")


def test_from_package_license_files_glob_patterns(
    package: ProjectPackage, default_license_files: tuple[str, ...]
) -> None:
    package.license_files = ("sub/**/*", "**/LICENSE")

    metadata = Metadata.from_package(package)

    assert metadata.license_files == (
        "LICENSE",
        *[f"sub/{f}" for f in default_license_files],
    )


def test_from_package_license_files_no_file_for_pattern(
    package: ProjectPackage, default_license_files: tuple[str, ...]
) -> None:
    package.license_files = ("COPYING*", "foo/*", "**/LICENSE")

    with pytest.raises(RuntimeError) as e:
        Metadata.from_package(package)
    assert str(e.value) == "No files found for license file glob pattern 'foo/*'"


def test_from_package_readme(package: ProjectPackage) -> None:
    assert package.root_dir
    readme_path = package.root_dir / "README.md"
    readme_path.write_text("This is a description\néöß", encoding="utf-8")

    package.readmes = (readme_path,)

    metadata = Metadata.from_package(package)

    assert metadata.description == "This is a description\néöß"


def test_from_package_multiple_readmes(package: ProjectPackage) -> None:
    assert package.root_dir
    readme_path1 = package.root_dir / "README1.md"
    readme_path1.write_text("Description 1", encoding="utf-8")

    readme_path2 = package.root_dir / "README2.md"
    readme_path2.write_text("Description 2", encoding="utf-8")

    package.readmes = (readme_path1, readme_path2)

    metadata = Metadata.from_package(package)

    assert metadata.description == "Description 1\nDescription 2"


@pytest.mark.parametrize(
    ("exception", "message"),
    [
        (FileNotFoundError, "Readme path `MyReadme.md` does not exist."),
        (IsADirectoryError, "Readme path `MyReadme.md` is a directory."),
        (PermissionError, "Readme path `MyReadme.md` is not readable."),
    ],
)
def test_from_package_readme_issues(
    package: ProjectPackage,
    mocker: MockerFixture,
    exception: type[OSError],
    message: str,
) -> None:
    package.readmes = (Path("MyReadme.md"),)

    mocker.patch("pathlib.Path.read_text", side_effect=exception)

    with pytest.raises(exception) as e:
        Metadata.from_package(package)

    assert str(e.value) == message


@pytest.mark.parametrize(
    ("authors", "expected_author", "expected_author_email"),
    [
        ([], None, None),
        (
            ["Sébastien Eustace <sebastien@eustace.io>"],
            "Sébastien Eustace",
            "sebastien@eustace.io",
        ),
        (["John Doe"], "John Doe", None),
        (["bob@example.com"], None, "bob@example.com"),
        (
            ["FirstName LastName firstname.lastname@company.com"],
            "FirstName LastName firstname.lastname@company.com",
            None,
        ),
        (
            [
                "Alice Example <alice@example.com>",
                "Bob Example <bob@example.com>",
            ],
            None,
            "Alice Example <alice@example.com>, Bob Example <bob@example.com>",
        ),
        (
            ["Alice Example", "Bob Example"],
            "Alice Example, Bob Example",
            None,
        ),
        (
            [
                "Alice Example <alice@example.com>",
                "Bob Example",
                "Carol Example <carol@example.com>",
            ],
            "Bob Example",
            "Alice Example <alice@example.com>, Carol Example <carol@example.com>",
        ),
        (
            [
                "Alice Example <alice@example.com>",
                "bob@example.com",
                "Documentation Team",
                "QA Team",
            ],
            "Documentation Team, QA Team",
            "Alice Example <alice@example.com>, bob@example.com",
        ),
        (
            [
                "@handle",
                "Alice <alice@example.com>",
            ],
            "@handle",
            "Alice <alice@example.com>",
        ),
        (
            [
                "Doe, John <john@example.com>",
                "Randy Döring <radoering.poetry@gmail.com>",
            ],
            None,
            '"Doe, John" <john@example.com>, Randy Döring <radoering.poetry@gmail.com>',
        ),
        (
            [
                "Alice <not-an-email>",
                "Bob <bob@example.com>",
            ],
            None,
            "Alice <not-an-email>, Bob <bob@example.com>",
        ),
    ],
)
def test_from_package_authors_and_maintainers(
    package: ProjectPackage,
    authors: list[str],
    expected_author: str | None,
    expected_author_email: str | None,
) -> None:
    package.authors = authors
    package.maintainers = authors

    metadata = Metadata.from_package(package)

    assert metadata.author == expected_author
    assert metadata.author_email == expected_author_email
    assert metadata.maintainer == expected_author
    assert metadata.maintainer_email == expected_author_email


@pytest.mark.parametrize("role", ["author", "maintainer"])
@pytest.mark.parametrize(
    "entries",
    [
        ["<Invalid"],
        ["Alice Example <alice@example.com>", "<Invalid"],
        ["Alice\r\nRequires-Dist: evil"],
        ["Alice\nBob"],
        ["Alice\rBob"],
        ["Alice <alice@example.com\r\nRequires-Dist: evil>"],
        ["Alice Example <alice@example.com>", "Bob\r\nLicense: MIT"],
        ["Alice Example <alice@example.com>", "Bob\n <bob@example.com>"],
    ],
)
def test_from_package_invalid_participants(
    package: ProjectPackage, role: str, entries: list[str]
) -> None:
    if role == "author":
        package.authors = entries
    else:
        package.maintainers = entries

    with pytest.raises(
        ValueError,
        match=(
            f"Invalid {role} string. Must be in the format: "
            "John Smith <john@example.com>"
        ),
    ):
        Metadata.from_package(package)


def test_from_package_multiple_pep621_authors_and_maintainers_metadata_content(
    tmp_path: Path,
) -> None:
    from email.parser import Parser

    from poetry.core.factory import Factory
    from poetry.core.masonry.builders.builder import Builder

    (tmp_path / "demo").mkdir()
    (tmp_path / "demo" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(
        """\
[project]
name = "demo"
version = "0.1.0"
authors = [
  { name = "Alice Example", email = "alice@example.com" },
  { name = "Bob Example", email = "bob@example.com" },
]
maintainers = [
  { name = "Carol Example", email = "carol@example.com" },
  { name = "Dave Example" },
]

[build-system]
requires = ["poetry-core>=2.0.0,<3.0.0"]
build-backend = "poetry.core.masonry.api"
""",
        encoding="utf-8",
    )

    poetry = Factory().create_poetry(tmp_path)
    parsed = Parser().parsestr(Builder(poetry).get_metadata_content())

    assert parsed["Author"] is None
    assert (
        parsed["Author-email"]
        == "Alice Example <alice@example.com>, Bob Example <bob@example.com>"
    )
    assert parsed["Maintainer"] == "Dave Example"
    assert parsed["Maintainer-email"] == "Carol Example <carol@example.com>"


def test_pep517_artifacts_preserve_mixed_and_email_only_participants(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import ast
    import tarfile
    import zipfile

    from email.parser import Parser

    from poetry.core.factory import Factory
    from poetry.core.masonry import api
    from poetry.core.masonry.builders.sdist import SdistBuilder

    project_dir = tmp_path / "pkg"
    (project_dir / "demo").mkdir(parents=True)
    (project_dir / "demo" / "__init__.py").write_text("", encoding="utf-8")
    (project_dir / "pyproject.toml").write_text(
        """\
[project]
name = "demo"
version = "0.1.0"
authors = [
  { name = "Alice Example", email = "alice@example.com" },
  { email = "bob@example.com" },
  { name = "Documentation Team" },
  { name = "QA Team" },
]
maintainers = [
  { name = "Carol Example", email = "carol@example.com" },
  { email = "ops@example.com" },
]

[build-system]
requires = ["poetry-core>=2.0.0,<3.0.0"]
build-backend = "poetry.core.masonry.api"
""",
        encoding="utf-8",
    )

    out_dir = tmp_path / "dist"
    out_dir.mkdir()
    monkeypatch.chdir(project_dir)

    wheel_name = api.build_wheel(str(out_dir))
    with zipfile.ZipFile(out_dir / wheel_name) as zf:
        wheel_meta = Parser().parsestr(
            zf.read("demo-0.1.0.dist-info/METADATA").decode("utf-8")
        )

    sdist_name = api.build_sdist(str(out_dir))
    with tarfile.open(out_dir / sdist_name, "r:gz") as tf:
        pkg_info_file = tf.extractfile("demo-0.1.0/PKG-INFO")
        assert pkg_info_file is not None
        sdist_meta = Parser().parsestr(pkg_info_file.read().decode("utf-8"))

    for parsed in (wheel_meta, sdist_meta):
        assert parsed["Author"] == "Documentation Team, QA Team"
        assert (
            parsed["Author-email"]
            == "Alice Example <alice@example.com>, bob@example.com"
        )
        assert parsed["Maintainer"] is None
        assert (
            parsed["Maintainer-email"]
            == "Carol Example <carol@example.com>, ops@example.com"
        )

    poetry = Factory().create_poetry(project_dir)
    setup_ast = ast.parse(SdistBuilder(poetry).build_setup())
    setup_kwargs_node = next(
        node.value
        for node in setup_ast.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "setup_kwargs"
            for target in node.targets
        )
    )
    assert isinstance(setup_kwargs_node, ast.Dict)
    participant_keys = {"author", "author_email", "maintainer", "maintainer_email"}
    setup_participants = {
        ast.literal_eval(key): ast.literal_eval(value)
        for key, value in zip(setup_kwargs_node.keys, setup_kwargs_node.values)
        if key is not None
        and isinstance(key, ast.Constant)
        and key.value in participant_keys
    }
    assert setup_participants == {
        "author": "Documentation Team, QA Team",
        "author_email": "Alice Example <alice@example.com>, bob@example.com",
        "maintainer": None,
        "maintainer_email": "Carol Example <carol@example.com>, ops@example.com",
    }
