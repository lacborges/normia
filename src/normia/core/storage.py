"""Versioned JSON files.

To change the format: raise SCHEMA, add the translation from the previous version to
TRANSLATIONS, and add a frozen example to tests/data/schemas. Never edit or remove an
existing translation or example.
"""

from __future__ import annotations

import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from normia.core.models import Standard
from normia.core.pictures import used_pictures

KIND = "normia.standard"
SCHEMA = 8


def _add_comment_rounds(content: dict) -> dict:
    return {**content, "standard": {**content["standard"], "comment_rounds": []}}


def _add_baselines(content: dict) -> dict:
    rounds = [
        {
            **group,
            "saved": "",
            "baseline_id": None,
            "comments": [{**comment, "history": []} for comment in group.get("comments", [])],
        }
        for group in content["standard"].get("comment_rounds", [])
    ]
    standard = {**content["standard"], "baselines": [], "comment_rounds": rounds}
    return {**content, "standard": standard}


def _add_pictures(content: dict) -> dict:
    return {**content, "standard": {**content["standard"], "pictures": {}}}


def _add_observations(content: dict) -> dict:
    return {**content, "standard": {**content["standard"], "observations": []}}


def _add_national_annexes(content: dict) -> dict:
    return {**content, "standard": {**content["standard"], "national_annexes": []}}


def _add_causes(content: dict) -> dict:
    return {**content, "standard": {**content["standard"], "causes": []}}


def _add_sources(content: dict) -> dict:
    standard = content["standard"]
    baselines = [{**b, "source": None} for b in standard.get("baselines", [])]
    rounds = [{**g, "sources": []} for g in standard.get("comment_rounds", [])]
    standard = {**standard, "source": None, "baselines": baselines, "comment_rounds": rounds}
    return {**content, "standard": standard}


# TRANSLATIONS[n] turns the content of a version n file into version n + 1.
TRANSLATIONS: dict[int, Callable[[dict], dict]] = {
    1: _add_comment_rounds,
    2: _add_baselines,
    3: _add_pictures,
    4: _add_observations,
    5: _add_national_annexes,
    6: _add_causes,
    7: _add_sources,
}


class FormatError(Exception):
    """The file is not a normia document that this version can read."""


@dataclass(frozen=True)
class Loaded:
    standard: Standard
    upgraded_from: int | None = None


def dumps(standard: Standard) -> str:
    content = {"kind": KIND, "schema": SCHEMA, "standard": standard.model_dump(mode="json")}
    # Pictures that no text mentions any more are not written.
    used = used_pictures(standard)
    pictures = content["standard"]["pictures"]
    content["standard"]["pictures"] = {key: pictures[key] for key in pictures if key in used}
    return json.dumps(content, ensure_ascii=False, indent=2) + "\n"


def loads(text: str) -> Loaded:
    try:
        content = json.loads(text)
    except json.JSONDecodeError as error:
        raise FormatError(f"This is not a valid JSON file: {error}") from error
    if not isinstance(content, dict) or content.get("kind") != KIND:
        raise FormatError("This JSON file is not a normia standard.")
    found = content.get("schema")
    if type(found) is not int or found < 1:
        raise FormatError("The format version of this file is missing or wrong.")
    if found > SCHEMA:
        raise FormatError(
            f"This file uses format version {found}, but this normia reads up to "
            f"version {SCHEMA}. Please update normia."
        )
    if not isinstance(content.get("standard"), dict):
        raise FormatError("This file contains no standard.")
    for version in range(found, SCHEMA):
        content = TRANSLATIONS[version](content)
    try:
        standard = Standard.model_validate(content.get("standard"))
    except ValidationError as error:
        raise FormatError(f"The content of this file is not valid:\n{error}") from error
    return Loaded(standard, found if found < SCHEMA else None)


def load(path: Path) -> Loaded:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as error:
        raise FormatError("This file is not UTF-8 text.") from error
    return loads(text)


def save(standard: Standard, path: Path) -> None:
    """Write a temporary file first, so an interrupted save never damages the document."""
    target = path.resolve()
    temporary = target.with_name(target.name + ".tmp")
    try:
        with temporary.open("w", encoding="utf-8", newline="\n") as file:
            file.write(dumps(standard))
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
