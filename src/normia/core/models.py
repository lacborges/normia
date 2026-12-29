"""Data models: a Standard holds nested Sections, which hold Articles.

An Article is one numbered paragraph, e.g. 8.2.1(3). Every node has an ``id`` that never
changes, so comments and history stay attached when the text is renumbered.
"""

from __future__ import annotations

from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, field_validator, model_validator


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
    national_choice: bool = False  # open to national choice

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
    national_choice: bool = False  # for annexes whose application is decided nationally
    articles: list[Article] = Field(default_factory=list)
    sections: list[Section] = Field(default_factory=list)


class Decision(StrEnum):
    """What the committee decided on a comment."""

    ACCEPTED = "accepted"
    PARTLY_ACCEPTED = "partly accepted"
    REFUSED = "refused"
    OPEN = "open"
    TO_CHECK = "to check"  # the table does not say it clearly


class EarlierDecision(_Model):
    """What a previous copy of the comment table said."""

    decision: Decision = Decision.TO_CHECK
    observations: str = ""
    source: str = ""  # title of that copy
    date: str = ""


class Comment(_Model):
    """One row of a committee comment table.

    The first group of fields is the row exactly as written. The second group is how normia
    understood it, and can be corrected by the user.
    """

    id: UUID = Field(default_factory=uuid4)
    label: str = ""  # "GB-004"
    line: str = ""
    clause: str = ""
    paragraph: str = ""
    kind: str = ""  # "ge", "te", "ed"
    text: str = ""
    proposal: str = ""
    observations: str = ""

    member: str = ""  # "GB"
    decision: Decision = Decision.TO_CHECK
    targets: list[UUID] = Field(default_factory=list)  # empty: still to be placed
    place_is_certain: bool = False
    history: list[EarlierDecision] = Field(default_factory=list)  # oldest first


class Source(_Model):
    """Where an imported text or comment table came from.

    The folder is not kept: it shows the names of one computer, means nothing on another, and
    travels with every copy of the document. The fingerprint finds the file again anywhere.
    """

    file: str = ""  # the name of the file, without its folder
    kind: str = ""  # "Word draft", "Word comment table", "PDF comment table"
    saved: str = ""  # when the file was last saved, as the file says
    size: int = 0  # in bytes
    sha256: str = ""  # fingerprint of the content
    imported: str = ""  # when it was imported
    normia: str = ""  # the version of normia that imported it
    options: str = ""  # choices made for the import, such as the text before the changes
    remarks: list[str] = Field(default_factory=list)  # what the import reported


class CommentRound(_Model):
    """One comment table, e.g. all the comments of an enquiry."""

    id: UUID = Field(default_factory=uuid4)
    title: str = ""
    date: str = ""  # as written in the table
    saved: str = ""  # when the latest imported copy was last saved, orders the copies
    baseline_id: UUID | None = None  # the earlier draft commented on, None for the current text
    comments: list[Comment] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)  # each copy of the table, in import order
    # Only between the import of a table and adding it to a standard, never in a file.
    _pictures: dict[str, Picture] = PrivateAttr(default_factory=dict)

    def take_pictures(self, pictures: dict[str, Picture]) -> None:
        self._pictures = pictures

    def give_pictures(self, standard: Standard) -> None:
        standard.pictures = {**self._pictures, **standard.pictures}
        self._pictures = {}


class Kind(StrEnum):
    ERROR = "error"
    AMBIGUITY = "ambiguity"
    CAVEAT = "caveat"
    NEED = "need"
    QUESTION = "question"


class Purpose(StrEnum):
    """Where an observation should lead to."""

    UNDECIDED = "undecided"
    CORRIGENDUM = "corrigendum"
    AMENDMENT = "amendment"
    THIRD_GENERATION = "3rd generation"
    NATIONAL_ANNEX = "national annex"


class State(StrEnum):
    OPEN = "open"
    DISCUSSION = "under discussion"
    SETTLED = "settled"
    REJECTED = "rejected"


class Proposal(_Model):
    """A new wording for an article, with the text it started from."""

    old_body: str = ""
    old_notes: str = ""
    body: str = ""
    notes: str = ""


class Observation(_Model):
    """Something noticed about the standard after the text was written."""

    id: UUID = Field(default_factory=uuid4)
    kind: Kind = Kind.ERROR
    purpose: Purpose = Purpose.UNDECIDED
    state: State = State.OPEN
    text: str = ""
    author: str = ""
    date: str = ""
    source: str = ""
    targets: list[UUID] = Field(default_factory=list)  # empty: the whole document
    comment_id: UUID | None = None  # the committee comment it comes from
    proposal: Proposal | None = None
    applied: str = ""  # date on which the proposal was put into the text


class Cause(_Model):
    """Why one part of the standard was changed in one version."""

    node_id: UUID
    version_id: UUID | None = None  # the version with the change, None for the current text
    comments: list[UUID] = Field(default_factory=list)
    observations: list[UUID] = Field(default_factory=list)
    note: str = ""


class Choice(StrEnum):
    UNDECIDED = "not decided"
    RECOMMENDED = "recommended value kept"
    NATIONAL = "national choice"
    INFORMATION = "additional information"
    # For the application of an annex:
    NORMATIVE = "normative"
    INFORMATIVE = "informative"
    NOT_APPLICABLE = "not applicable"


class NationalChoice(_Model):
    """What one country says about one article or annex of the standard."""

    target: UUID
    choice: Choice = Choice.UNDECIDED
    text: str = ""
    rationale: str = ""  # internal
    # The text of the standard when the choice was made, to notice later changes.
    parent_text: str = ""
    parent_reference: str = ""


class NationalAnnex(_Model):
    """The national annex of one country, linked to the standard by the ids of its articles."""

    id: UUID = Field(default_factory=uuid4)
    country: str  # "CH"
    code: str = ""  # "SN EN 1993-1-10/NA"
    title: str = ""
    edition: str = ""
    introduction: str = ""
    choices: list[NationalChoice] = Field(default_factory=list)


class Picture(_Model):
    """A picture used in the texts, which refer to it as ``![Picture](picture:key)``."""

    media_type: str  # "image/png", "image/jpeg" or "image/svg+xml"
    data: str  # base64
    width: int = 0  # wanted width on the screen in pixels, 0 for the natural one


class Baseline(_Model):
    """An earlier version of the text, kept as it was, like a commit in git.

    A section or article that still exists has the same id here and in the current text.
    """

    id: UUID = Field(default_factory=uuid4)
    title: str = ""
    date: str = ""
    note: str = ""  # what this version is about
    source: Source | None = None  # the file it was imported from, if any
    sections: list[Section] = Field(default_factory=list)


class Standard(_Model):
    """A complete document, e.g. one Eurocode part or one national annex."""

    id: UUID = Field(default_factory=uuid4)
    code: str = ""  # "EN 1992-1-1"
    title: str = ""
    edition: str = ""  # "2023", "prEN 2021-09"
    language: str = "en"
    # Name, date and note of the current version of the text
    version: str = ""
    version_date: str = ""
    version_note: str = ""
    source: Source | None = None  # the file the current text was imported from, if any
    sections: list[Section] = Field(default_factory=list)
    baselines: list[Baseline] = Field(default_factory=list)  # oldest first
    comment_rounds: list[CommentRound] = Field(default_factory=list)
    observations: list[Observation] = Field(default_factory=list)
    causes: list[Cause] = Field(default_factory=list)
    national_annexes: list[NationalAnnex] = Field(default_factory=list)
    pictures: dict[str, Picture] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _ids_are_unique(self) -> Standard:
        for sections in (self.sections, *(baseline.sections for baseline in self.baselines)):
            seen = {self.id}
            stack = list(sections)
            while stack:
                section = stack.pop()
                stack.extend(section.sections)
                for node in (section, *section.articles):
                    if node.id in seen:
                        raise ValueError(f"id {node.id} is used more than once")
                    seen.add(node.id)
        return self


Node = Standard | Section | Article
