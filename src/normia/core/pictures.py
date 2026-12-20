"""Pictures of a standard. They are stored in the document, the texts refer to them by a key."""

from __future__ import annotations

import base64
import hashlib
import re
from collections.abc import Iterator

from normia.core.models import Picture, Section, Standard

LINK = re.compile(r"!\[([^\]]*)\]\(picture:([0-9a-f]+)\)")


class PictureError(Exception):
    """The picture cannot be read."""


def add_picture(pictures: dict[str, Picture], picture: Picture) -> str:
    """The same picture with the same width gets the same key and is stored once."""
    content = f"{picture.media_type} {picture.width} {picture.data}"
    key = hashlib.sha256(content.encode()).hexdigest()[:16]
    pictures[key] = picture
    return key


def picture_link(key: str) -> str:
    return f"![Picture](picture:{key})"


def picture_bytes(picture: Picture) -> bytes:
    return base64.b64decode(picture.data)


def without_pictures(text: str) -> str:
    return LINK.sub(" ", text)


def _texts(sections: list[Section]) -> Iterator[str]:
    for section in sections:
        for article in section.articles:
            yield from (article.body, article.notes, article.rationale)
        yield section.title
        yield from _texts(section.sections)


def used_pictures(standard: Standard) -> set[str]:
    used: set[str] = set()
    for sections in (standard.sections, *(b.sections for b in standard.baselines)):
        for text in _texts(sections):
            used.update(match[2] for match in LINK.finditer(text))
    for group in standard.comment_rounds:
        for comment in group.comments:
            for text in (comment.text, comment.proposal, comment.observations):
                used.update(match[2] for match in LINK.finditer(text))
    for annex in standard.national_annexes:
        for text in (annex.introduction, *(c.text for c in annex.choices)):
            used.update(match[2] for match in LINK.finditer(text))
    for observation in standard.observations:
        texts = [observation.text]
        if observation.proposal:
            texts += observation.proposal.model_dump().values()
        for text in texts:
            used.update(match[2] for match in LINK.finditer(text))
    return used
