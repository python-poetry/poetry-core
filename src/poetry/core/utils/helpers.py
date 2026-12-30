from __future__ import annotations

import unicodedata

from email.utils import parseaddr
from pathlib import Path

from packaging.utils import canonicalize_name

from poetry.core.utils.patterns import AUTHOR_REGEX


def combine_unicode(string: str) -> str:
    return unicodedata.normalize("NFC", string)


def module_name(name: str) -> str:
    return canonicalize_name(name).replace("-", "_")


def parse_requires(requires: str) -> list[str]:
    lines = requires.split("\n")

    requires_dist = []
    current_marker = None
    for line in lines:
        line = line.strip()
        if not line:
            continue

        if line.startswith("["):
            # extras or conditional dependencies
            marker = line.lstrip("[").rstrip("]")
            if ":" not in marker:
                extra, marker = marker, ""
            else:
                extra, marker = marker.split(":")

            if extra:
                if marker:
                    marker = f'({marker}) and extra == "{extra}"'
                else:
                    marker = f'extra == "{extra}"'

            if marker:
                current_marker = marker

            continue

        if current_marker:
            line = f"{line} ; {current_marker}"

        requires_dist.append(line)

    return requires_dist


def readme_content_type(path: str | Path) -> str:
    suffix = Path(path).suffix
    if suffix == ".rst":
        return "text/x-rst"
    elif suffix in (".md", ".markdown"):
        return "text/markdown"
    else:
        return "text/plain"


def parse_person(person: str, role: str) -> tuple[str | None, str | None]:
    """Parse an author or maintainer string into (name, email)."""
    if "\r" in person or "\n" in person:
        raise ValueError(
            f"Invalid {role} string. Must be in the format: "
            "John Smith <john@example.com>"
        )

    match = AUTHOR_REGEX.match(person)
    if match is None:
        raise ValueError(
            f"Invalid {role} string. Must be in the format: "
            "John Smith <john@example.com>"
        )

    name, email = match.group("name"), match.group("email")
    if (
        email is None
        and "@" in name
        and not any(c.isspace() for c in name)
        and parseaddr(name)[1] == name
    ):
        return None, name

    return name, email
