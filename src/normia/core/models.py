"""Data models: a Standard holds nested Sections, which hold Articles.

An Article is one numbered paragraph, e.g. 8.2.1(3). Every node has an ``id`` that never
changes, so comments and history stay attached when the text is renumbered.
"""

from __future__ import annotations

from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class _Model(BaseModel):
    # Unknown fields are refused: dropping them silently would lose data on the next save.
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class Article(_Model):
    """One numbered paragraph."""

    id: UUID = Field(default_factory=uuid4)
    number: str = ""  # without brackets: "3", "3a"
    title: str = ""  # optional, most Eurocode paragraphs have none
    body: str = ""  # Markdown, formulas in LaTeX
    notes: str = ""  # NOTES published with the paragraph
    rationale: str = ""  # background for drafters, never published
    tags: list[str] = Field(default_factory=list)

    @field_validator("tags")
    @classmethod
    def _clean_tags(cls, tags: list[str]) -> list[str]:
        unique: dict[str, str] = {}
        for tag in (t.strip() for t in tags):
            if tag:
                unique.setdefault(tag.casefold(), tag)
        return list(unique.values())


class Section(_Model):
    """A clause or subclause: its own paragraphs first, then its subsections."""

    id: UUID = Field(default_factory=uuid4)
    number: str = ""  # complete number: "8.2.1", "A.3"
    title: str = ""
    articles: list[Article] = Field(default_factory=list)
    sections: list[Section] = Field(default_factory=list)


class Standard(_Model):
    """A complete document, e.g. one Eurocode part or one national annex."""

    id: UUID = Field(default_factory=uuid4)
    code: str = ""  # "EN 1992-1-1"
    title: str = ""
    edition: str = ""  # "2023", "prEN 2021-09"
    language: str = "en"
    sections: list[Section] = Field(default_factory=list)

    @model_validator(mode="after")
    def _ids_are_unique(self) -> Standard:
        seen = {self.id}
        stack = list(self.sections)
        while stack:
            section = stack.pop()
            stack.extend(section.sections)
            for node in (section, *section.articles):
                if node.id in seen:
                    raise ValueError(f"id {node.id} is used more than once")
                seen.add(node.id)
        return self


Node = Standard | Section | Article
