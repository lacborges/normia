# normia specification

Version 0.1, 2026-12-20. Status: phase 0 is built, and parts of
phases 1 to 3 (see section 12). The rest is a proposal.

## 1. Purpose

The 2nd generation of the Eurocodes and the national annexes are in a late stage of development. The
texts exist mostly as PDF files, sometimes as Word files. The comments made at each stage, and the
decisions on them, are spread over Word tables that point to paragraphs of a specific draft.

normia brings these together around the paragraph. For any paragraph, a drafter can see its current
text, why it says this, what was commented, what was decided, and what is still open.

| Goal | What it means |
|---|---|
| Help drafters | Edit, review and discuss a standard in one place, alone or as a committee |
| Follow the evolution | Know how each paragraph changed between drafts, and why |
| Prepare updates | Turn collected remarks into corrigenda and amendments |
| Ease the 3rd generation | Start from a structured record of needs and caveats, not from old e-mails |

normia is not a general word processor, and it does not replace the official CEN and ISO platforms.

## 2. Users and roles

Roles apply to a shared project. With a local file, the user can do everything.

| Action | Member | Reviewer | Convenor |
|---|---|---|---|
| Read the standard and its history | yes | yes | yes |
| Add an observation | yes | yes | yes |
| Propose a change to the text | yes | yes | yes |
| Give a formal review opinion on a proposal | no | yes | yes |
| Accept, partly accept or refuse a proposal | no | no | yes |
| Create a baseline, import a draft, manage members | no | no | yes |

Roles are given per project: the same person can be convenor of one and member of another.

## 3. Data model

### 3.1 Built (file format version 8)

```
Standard   id, code, title, edition, language, sections, baselines, comment_rounds,
│            version, version_date, version_note, source, observations (section 6),
│            national_annexes (section 3.3), causes (section 6.1), pictures
├ Section  id, number, title, articles, sections
│ └ Article  id, number, title, body, notes, rationale, tags
├ Baseline  id, title, date, note, source, sections (an earlier version, kept as it was)
└ CommentRound  id, title, date, saved, baseline_id, comments, sources (one per copy imported)
  └ Comment  the row as written: label, line, clause, paragraph, kind, text, proposal, observations
             as understood: member, decision, targets, place_is_certain, history
```

- An **Article** is one numbered paragraph, such as 8.2.1(3).
- A **Section** holds its own paragraphs first, then its subsections, to any depth. Annexes are
  sections numbered A, B and so on.
- `body` is Markdown with LaTeX formulas between `$` signs, or `$$` for a formula on its own line. In tables,
  `||` merges a cell with the one on its left and `^^` with the one above.
- Pictures are stored once inside the document as PNG, JPEG or SVG. The text refers to them as
  `![Picture](picture:key)`. Pictures that no text uses are not written to the file.
- `notes` are the NOTES published with the paragraph. `rationale` is background and is not published.
- A **Source** records the file a text or a table was imported from: name (never the folder), kind, date last
  saved, size, SHA-256 fingerprint, date of the import, version of normia, choices (such as the side of the
  tracked changes) and what the import reported. The file itself is not stored. "Find the file in a folder"
  searches a folder and its subfolders by fingerprint, so a renamed file is found too. Sources are left out of
  the file sent to a country.
- `id` is permanent. Numbers are labels and can be changed, duplicated or missing; normia reports such
  numbering issues without blocking the work.

### 3.2 Planned

| Object | Content | Phase |
|---|---|---|
| Provision type | Requirement (shall), recommendation (should), permission (may), possibility (can), information | 1 |
| Figure, table, formula | Numbered objects with their own identity, attached to an article | 1 |
| Cross-reference | Link to a node of the same or another standard; survives renumbering | 1 |
| Comment progress | Next step and progress of the work on a comment (section 5) | 3 |
| Proposal | Suggested change to an article, with its reason and decision (section 7) | 4 |

### 3.3 National annexes

The annexes of all countries are kept in the file of the standard. Each one has a country, code, title, edition
and introduction, and a list of choices. A choice belongs to an article or an annex of the standard through its
permanent `id`, so it survives renumbering.

| For an article | For an annex |
|---|---|
| Not decided, recommended value kept, national choice, additional information | Not decided, normative, informative, not applicable, additional information |

Built:

- Places open to national choice are found from the text (mentions of the national annex, informative annexes)
  and can be marked or unmarked by hand. In the pilot these are exactly the 7 places the standard lists.
- The choices of all countries are shown beside the selected paragraph, and in a table of places by country.
- A choice remembers the text of the standard it was made for. If that text changes, also through a new version,
  the choice is marked to be checked, with the changes.
- **Sending to a country:** a normal normia file with the text of the standard and one annex. Comments,
  observations, rationale, tags, earlier versions and other countries are left out. The returned file is compared
  and taken over after confirmation.
- Word reports: the annex of one country, without the internal reasons, and the overview of all countries.

Not built yet: national versions in several languages. The consolidated text is an export, see section 8.

## 4. Importing existing texts

Most sources are PDF, some are Word. Word is always preferred when both exist, because its structure and
formulas are better preserved.

1. **Read** the file and propose a structure from the numbering, fonts and positions.
2. **Review**: the user sees the source page beside the proposed tree and corrects it. Doubtful parts are
   marked. Nothing is silently dropped: unplaced text goes into a visible list.
3. **Match** with the previous version, if there is one, so that paragraphs keep their `id`. Matching uses
   number and text similarity. Uncertain matches are confirmed by the user.
4. **Save** as a new baseline.

Known difficulties:

- **Formulas** in PDF files often come out wrong, sometimes with a wrong digit. They are imported as a
  picture of the source, then transcribed to LaTeX and marked as verified by a person.
- **Tables and figures** are imported as pictures first; tables can be rebuilt afterwards.
- **Word files are not uniform.** Headings use styles, but paragraph numbers such as (1) are sometimes typed
  and sometimes generated by Word, in the same document. Generated numbers must be computed, because they
  are not in the text. Drafts may also contain tracked changes: the user chooses the text with the changes
  accepted or the original text.
- Headers, footers, line numbers and watermarks have to be removed. Committee PDF files carry the name or
  e-mail address of the person who downloaded them on every page; this must never reach the imported text.
- Scanned pages would need text recognition. This is not planned.

### 4.1 Built: drafts from Word

- Headings become sections and numbered paragraphs become articles, with both typed and generated numbers.
- The user chooses the text before or with the tracked changes.
- Indices, Greek symbols and Word formulas become LaTeX; tables become Markdown.
- Formulas of the old Equation Editor and MathType are kept as the drawing Word stores with them (WMF or EMF),
  converted to SVG. Letters keep the place given to each of them, Greek letters are read in their own character
  set, and the signs of the fonts Symbol and MT Extra are translated. Signs of MT Extra whose meaning is not
  certain are left out and reported, so that the formula is compared with the source.
- Text without a number, such as the foreword or a definition, becomes one article without a number.
- Doubtful paragraphs get the tag `import-check` and are listed in a report that leads to each of them.
- Checked on the five pilot drafts, before and with their changes: no text is lost.

- Pictures are imported with the cropping made in Word; the part cut off is really removed. Old Windows
  drawings (WMF, EMF) are converted to SVG by normia itself, so no other program is needed.

Not built yet: shapes drawn in Word itself, such as arrows on top of a picture (their labels are imported as a
list, and the paragraph is marked), hatching in EMF drawings (shown grey), footnotes (counted in the report) and comparison with the source page. A note in
the middle of a list is moved to the notes of its paragraph, so its exact position is lost.

### 4.2 Built: versions

Versions work like commits in git: each one is kept complete, with a name, a date and a note, and the changes
from one to the next can always be shown.

- **Newer version:** the imported file becomes the current text and the present text is kept as a version.
  Rationale, tags, observations and national choices go along with their paragraph. Comments stay with the
  version they were written for.
- **Earlier draft:** added to the history at its place in time, by the date on which the file was last saved.
- **Save as a version:** keeps the present text before going on with the editing.
- **Changes:** new, changed, renumbered and removed parts, marked in the tree and listed for each version, also
  as a Word report with the comments on the old text.
- A paragraph or clause that is recognised in a later text gets the same `id` there. The comparison uses the
  words, then the number and the title of the clause. Matches below 75 % similarity are listed for checking.
- "Earlier drafts" shows the selected paragraph in each draft with the words added and removed. A wrong match
  is undone with "Not the same paragraph". Joining two paragraphs by hand is not built yet.
- Pilot: 74 of 79 paragraphs of version 16 and 45 of 55 of version 10 were recognised. The others were
  removed or rewritten.

Not built yet: parallel branches, and going back to an earlier version.

## 5. Importing committee comments

The comments were delivered at several stages as Word tables with roughly the same structure. Each row
points to a section or paragraph of **one specific version** and was accepted, partly accepted or refused
with a code.

The tables examined so far (EN 1993-1-10, several stages) all use the standard template, with one table of
eight columns: member body, line number, clause, paragraph/figure/table, type of comment, comment, proposed
change, observations of the secretariat. The decision is written in the last column.

### 5.1 Decision codes

| Code | Meaning | Decision in normia | Next step |
|---|---|---|---|
| (1) | Fully accepted | Accepted | Project team |
| (2) | Accepted with changes | Partly accepted | Project team |
| (3) | Rejected, with a reason | Refused | None |
| (4) | Clarification or further discussion needed | Open | Comment author or working group |
| (5) | Implementation as proposed decided by the subcommittee | Accepted | Project team |
| (6) | Proposal under discussion in the working group or subcommittee | Open | Working group or subcommittee |

Recent tables use words instead: "Accepted", "Rejected", "To be discussed". The mapping is therefore a list
that can be edited for each import.

### 5.2 What the import must handle

- **Decisions:** text after the code (reason, action, reference), several codes in one row, rows that only
  say "see" another comment, spelling mistakes, question marks.
- **Targets:** clause and paragraph in one cell or in the wrong column, several targets in one row, parts of
  a paragraph ("1st sentence", "NOTE 1", "(iii)"), figures, tables, formulas, the foreword, the whole
  document, and references written in another language.
- **Comment numbers:** irregular forms, with the member body sometimes missing or repeated many times.
- **Types:** mixed upper and lower case, and combinations such as "te/ed".
- **Colours:** they do not give the decision, which is read only from the code or the words. In the one table
  that records the project team's work, green cells (including all the rejected comments) appear to mean
  "dealt with" and orange cells "open question". The import keeps the colour and may suggest a progress
  state from it, which the user confirms.
- **Cell content:** tracked changes, pictures and formulas occur inside cells.
- **Successive copies of one table:** the same comments come back with updated decisions. They must be
  recognised as the same comments, and the earlier decisions kept as history.

### 5.3 Principles

- A comment is attached to the paragraph **of the baseline it was written for**, then followed to the
  current text through the permanent `id`.
- The import suggests the baseline by comparing the passages quoted in the comments with the available drafts,
  and the user confirms it. File names are not reliable: a draft named "3rd draft" is the one commented on
  as "final draft".
- The decision, the next step and the progress of the work are separate fields.
- The original row is kept unchanged beside the interpreted values.
- Doubtful rows, and rows whose target is not found, go into a list to be settled by hand.

### 5.4 Pilot material

| Comments | Draft they refer to | Basis |
|---|---|---|
| Second draft, 2020 | Version 10, before its tracked changes | 45 of 60 quoted passages found, next best draft 20 |
| Final draft, 2021 | Version 16 ("3rd draft") | 35 of 55 found, next best draft 19 |
| Enquiry, 2023 | Enquiry draft, before its tracked changes | 35 of 53 found, version 25 almost equal (34); chosen by name and date |
| Amendment 1, 2026 | Not available | See Q8 |

The enquiry ballot result is also available as a PDF file. It contains the votes and the same comments before
they were answered: 178 of the 181 were matched automatically. This makes it a good test for reading comment
tables from PDF, with the Word table as the reference (done, see 5.5).

Versions 24 and 25 lie between the final draft and the enquiry. They have no comment table, and are useful to
test the comparison of drafts.

### 5.5 Built: comment tables from Word and PDF

- Each comment is attached to its paragraph, or to the paragraph that contains the table, figure or formula
  it names. If the place does not exist in the draft, it goes to the nearest clause above and is marked.
- The comments panel shows the comments on the selected part and everything inside it, filtered by decision.
- The view "Place to check" lists the doubtful places of the whole document; the user selects the right
  paragraph and confirms. Decisions can be corrected in the same panel.
- Enquiry round of the pilot: 181 comments, 156 placed exactly, 25 places and 12 decisions to check.

- The draft is suggested from the passages quoted in the comments. Comments on an earlier draft follow their
  paragraph to the current text; those whose paragraph is gone have their own view.
- Another copy of a known table updates the decisions. The earlier ones go to the history of each comment, in
  the order in which the files were saved, whatever the order of import.
- If a draft numbers its subclauses from 0 and the comments count from 1, the shift is recognised.
- The three rounds of the pilot together: 613 comments, 574 placed exactly in their own draft, 31 on text that
  no longer exists.

PDF tables:

- The cells are found from the lines drawn around them, so page headers, footnotes and the stamp with the
  name of the person who downloaded the file stay outside. Tables without lines and scanned pages are refused.
- A row cut by the end of a page becomes one comment again: the first row of a page without a label and a type
  goes on from the page before.
- Enquiry round of the pilot: all 181 comments found, and 156 placed exactly, the same as from the Word table.
- A table without any answer gives open comments. The answered Word table is then recognised as another copy
  and completes it. An unanswered copy never replaces an answer, whatever the dates of the files.
- Formulas and pictures are not read from PDF. If the Word copy has them, its text replaces the one from PDF.

Not built yet: following "see" references, and the votes of a ballot result.

## 6. Follow-up after publication

An **observation** is attached to an article, a section or the whole document.

| Field | Values |
|---|---|
| Kind | Error, ambiguity, caveat, need, question |
| For | Corrigendum, amendment, 3rd generation, national annex, undecided |
| State | Open, under discussion, settled, rejected |
| Content | Text, author, date, source |
| Origin | The committee comment it comes from, if any |
| Proposed text | New text and notes of one article, with the text it started from |

Built:

- Observations are recorded beside the text, filtered by purpose, and counted in the tree while they are open.
- A comment becomes an observation with one click. A refused comment is taken as a need for the 3rd generation.
- A new text is written beside its changes. If the article is edited later, the proposal is marked as outdated.
- Reports in Word, with formulas that can be edited: draft corrigendum and draft amendment (place, old text,
  new text, reason), points for the 3rd generation, points for the national annexes, all open observations.
- There is no fixed CEN format for corrigenda, as far as known. In long texts only the changed passages are
  given. Rejected observations are left out; those without a proposed text are listed at the end.

Not built yet: observations on several articles at once, and links between observations.

### 6.1 Built: the drafting cycle

```
comment → observation → proposed text → put into the text → version → corrigendum
```

- **Put into the text** replaces the article by the proposed wording. The observation becomes settled and keeps
  the old text, so that it still appears in the corrigendum. All settled proposals can be put in at once; one
  that no longer fits to the text is left out.
- **Reasons:** every change of a version can be linked to the comments and observations that led to it, and to a
  note. This is done by itself for proposals. For imported drafts normia lists the comments on the same
  paragraph as possible reasons, and the user confirms them.
- A comment shows the change it led to.
- **Accepted, but the text is unchanged:** finds accepted comments that were forgotten. For comments on the
  current text it is the list of what is still to be done.

From the observations normia prepares:

- a **corrigendum or amendment draft**: old text, new text and reason, in paragraph order;
- a **3rd generation file**: open needs and caveats per section, with their history;
- an **overview**: the paragraphs that attract the most remarks, and what is still open.

## 7. Working together

### 7.1 Changes go through proposals

Nobody edits the reference text of a shared standard directly.

```
draft → submitted → under review → accepted / partly accepted / refused
                                 ↘ withdrawn by its author
```

- A proposal contains the new text, the reason and the revision of the article it started from.
- Reviewers give an opinion; the convenor decides and records why.
- "Partly accepted" means that the convenor edits the proposed text before accepting it.
- Accepting creates a new revision of the article. Old revisions are never deleted.
- If the article changed since the proposal was written, it is marked as outdated, and the author or the
  convenor must compare the two texts before a decision.

### 7.2 Local files and synchronisation

- A local file works without any account or connection.
- A shared project keeps a local copy, so it can be read and worked on offline.
- Synchronising downloads the accepted text and uploads the user's observations and proposals. Because
  the reference text is changed only by the convenor, two people cannot overwrite each other.
- A shared standard can be exported to a local file, and a local file can start a shared project, if the
  user's role allows it.

### 7.3 Server

- A web API (proposal: FastAPI) in front of PostgreSQL. It uses the same Pydantic models.
- The server checks every permission. The desktop application only hides what is not allowed.
- HTTPS only. Sign-in through OpenID Connect, so that committees can use existing accounts (Q3).
- Every change records who, when and why. Daily backups with a tested restore.
- Hosting in Europe is recommended, given the content.

## 8. Exports

| Format | Use | Content |
|---|---|---|
| Word | Passing the text to the official editing process | Heading styles, real tables, formulas that can be edited |
| PDF | Reading and meetings | Contents, bookmarks, sharp formulas, page numbers |
| Markdown | Comparing, publishing on a website | Text with LaTeX formulas, pictures in a folder beside it |
| JSON | Exchange and archive | Everything |

- **Only the published text is exported.** The rationale can be added on request. Comments, observations and
  tags are never part of an export, so that internal notes do not leak.
- **With a national annex:** the choices of one country stand below the article they belong to, which gives one
  consolidated text.
- The Word export can be imported again. In the pilot all 134 parts keep their structure and their text; seven
  formulas are written slightly differently but mean the same.
- The PDF contains the free font Liberation Sans, so it looks the same everywhere.

Not built yet: the CEN template for Word, and numbering of formulas and tables by Word itself.

## 9. User interface

The window has three parts: the tree of the standard, the work on it, and what others say about it.

| Part | Content |
|---|---|
| Left | Searchable tree with the number of comments, open observations and changes |
| Centre | Overview, Edit, Preview, Versions, National choices |
| Right | For the selected part: Comments, Earlier drafts, Observations, National annexes |

Built:

- **Start page:** import, open, new, and recent documents. Files can be dropped on the window.
- **Import in one step:** all the Word files of a standard at once. normia recognises drafts and comment tables
  from their content, orders the drafts by the date they were saved, and finds the draft of each table. The user
  can correct what it recognised. The 10 pilot files take about 3 seconds.
- **Overview:** what is left to do, each line leading to the place where it is done; comments by clause and by
  member body.
- **Undo and redo** for every change of the document, up to 100 steps, and going back to the paragraphs visited.
- **Editor:** published text and drafters' information are separated; buttons for indices, fractions, numbered
  formulas and Greek letters; pictures can be inserted.
- **Preview** of a paragraph, a clause or the whole document, with formulas, tables and pictures.
- Light and dark theme, or as the system. The window remembers its size, its columns and the theme.
- A state is never shown by a colour alone: its name is always written beside it.
- Protection against losing unsaved changes.
- **User manual** (F1, Help menu): a Markdown file in the package with its own window, contents and search.
  Its pictures are taken from the invented example by `tools/manual_pictures.py`. A test checks that every
  menu the manual names exists. The GitHub wiki is made from the same file by `tools/wiki.py`, one page for
  each chapter, so there is one text to maintain.

Planned: warning when the file was changed by someone else, keyboard shortcuts for all panels, and other
languages of the interface (French first).

Principle: advanced functions appear only when they are useful. A user who opens a local file sees no
committee functions.

## 10. Architecture

```
gui  (PySide6)  ──►  core  (models, tree, checks, storage, import, export)
                       ▲
server (FastAPI) ──────┘ ──►  PostgreSQL
```

- The core has no Qt and no network access, and is shared by the application and the server.
- Files are versioned. Older files are translated on opening; files from a newer version are refused.
- Local files are plain JSON, including the pictures. The pilot with three drafts and 613 comments takes 3 MB.

## 11. Copyright and confidentiality

- Standards belong to CEN, ISO and the national bodies. The right to store and share a text in normia must
  be clarified with them before a shared server is opened (Q4).
- The normia code is public under AGPL-3.0. Real texts and committee papers never enter the repository;
  `references/`, PDF and Word files are ignored by git.
- normia sends nothing over the network unless the user connects to a shared project.

## 12. Phases

| Phase | Content | State |
|---|---|---|
| 0 | Project, data models, JSON files, window with tree and editor | Built |
| 1 | Preview with formulas, figures and tables, provision types, cross-references, undo | Preview, pictures and undo built |
| 2 | Word and PDF import with review, baselines, comparison, Markdown, DOCX and PDF export | Word import, comment tables from PDF, versions and all exports built |
| 3 | Comment tables, observations, corrigendum and 3rd generation reports, national annexes | Comments from Word, observations, national annexes and reports built |
| 4 | Server, accounts, roles, proposals, synchronisation | |
| 5 | Trial with one committee, corrections | |
| 6 | Installers for Linux, Windows and macOS, built by GitHub Actions | `.deb` and `.AppImage` tested; Windows and macOS prepared |

The installers were prepared before phase 4, to find problems on Windows and macOS early. They are not signed:
Windows and macOS warn the user at the first start. Signing needs a paid certificate for each system (Q10).

## 13. Open questions

| No. | Question | Needed for |
|---|---|---|
| Q3 | Who runs the server, and which accounts do the committee members already have? | Phase 4 |
| Q4 | Under which conditions do CEN and the national bodies allow the texts to be stored and shared? | Phase 4 |
| Q6 | Must several languages of the same standard be linked paragraph by paragraph? | Phase 3 |
| Q10 | Who pays for and holds the certificates to sign the Windows and macOS installers? | Phase 6 |
| Q8 | Can the published EN 1993-1-10 and its 2025 amendment draft be obtained? The latest comments refer to them | Phase 3 |

## 14. Decisions

| Date | Decision |
|---|---|
| 2026-12-20 | An Article is one numbered paragraph, not a whole clause |
| 2026-12-20 | The application reaches the shared database through a web API, never directly |
| 2026-12-20 | Members propose changes; the convenor accepts, partly accepts or refuses them |
| 2026-12-20 | A national annex is a separate Standard linked to its parent |
| 2026-12-20 | Published notes and internal rationale are separate fields |
| 2026-12-20 | EN 1993-1-10 is the pilot: short, with Word drafts and comment tables from several stages |
| 2026-12-20 | Comment codes: (1) accepted, (2) accepted with changes, (3) rejected, (4) to clarify, (6) under discussion |
| 2026-12-20 | Colours in comment tables never decide the status of a comment |
| 2026-12-20 | The Word and comment imports are built before phase 1, to work with real comments early |
| 2026-12-20 | Earlier drafts are stored in the same file; a paragraph keeps one `id` through all drafts |
| 2026-12-20 | Pictures are stored inside the JSON file, so that a document stays one file |
| 2026-12-20 | The corrigendum draft has its own simple layout: place, old text, new text, reason |
| 2026-12-20 | National annexes are kept in the file of the standard, with export and import for one country |
| 2026-12-20 | Importing a newer draft keeps the former text as a version with its changes, like a commit in git |
| 2026-12-20 | Undo keeps earlier states of the whole document, so that it covers every function |
| 2026-12-20 | Possible reasons of a change are only proposed; the user confirms them |
| 2026-12-30 | Every import records its source file, by name and fingerprint; folders and the file itself are not kept |
| 2026-12-29 | The user manual is in English, ships inside the application, and covers only what is built |
