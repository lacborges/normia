# normia user manual

normia helps you write a technical standard paragraph by paragraph and follow it over time. It shows
each paragraph with its text and its history. Beside it you see the committee comments on it, what was
decided, and what is still open. From these you prepare corrigenda, amendments and the next
generation of the standard.

This manual describes version 0.1. Press **F1** in normia to open it. The pictures show an invented
standard about garden sheds, which comes with normia as `garden_sheds.json`.

**Contents**

1. Words used in normia
2. Install and start
3. The window
4. Start a document
5. Write and edit the text
6. Committee comments
7. Versions and earlier drafts
8. Observations and proposed texts
9. Reports
10. National annexes
11. Export
12. Files, safety and confidentiality
13. Keyboard shortcuts
14. When something goes wrong
15. Not possible yet

## 1. Words used in normia

| Word | Meaning |
|---|---|
| Standard | One document, such as one Eurocode part or one national annex. |
| Section | A clause or subclause with its full number, such as 8.2.1 or A.3. Sections contain other sections. |
| Article | One numbered paragraph, quoted as 8.2.1(3). This is the unit you edit and comment on. |
| Version | A complete state of the text, like a draft sent out for comments. |
| Comment round | One comment table, such as the comments of the enquiry. |
| Observation | Something you notice about the text: an error, an ambiguity, a caveat, a need or a question. |
| National choice | What one country says about one article or annex. |
| Notes | The NOTES printed with a paragraph. They are published. |
| Rationale | Background for the drafters: why the paragraph says what it says. It is never published. |

normia never renumbers anything by itself. Other texts quote the numbers, so you always change them
yourself.

## 2. Install and start

Download the installer of your system from <https://github.com/lacborges/normia/releases>. Python is not
needed.

| System | File | What to do |
|---|---|---|
| Windows 10 or 11 | `normia-…-windows-setup.exe` | Run it. |
| macOS 14 (Sonoma) or later | `normia-…-macos-….dmg` | Open it and drag normia to Applications. |
| Ubuntu 22.04, Debian 12 or later | `normia_…_amd64.deb` | Open it with the software centre, or run `sudo apt install ./normia_…_amd64.deb`. |
| Other Linux systems | `normia-…-x86_64.AppImage` | Make it executable (in its properties, or `chmod +x`), then double-click it. |

The installers are not signed yet, so the first start shows a warning:

- **Windows:** choose **More info**, then **Run anyway**.
- **macOS:** try to open normia once. Then open **System Settings › Privacy & Security** and choose
  **Open Anyway**.

## 3. The window

![The main window](window.png)

The window has three columns:

- **Left: the tree of the standard.** It shows every section and article. The columns beside it count the
  comments (**Com.**) and the open observations (**Obs.**). **Change** says what is new or changed since
  the previous version. Type in the search field to keep only the parts whose number, text or tag
  contains what you typed.
- **Centre: your work on the selected part.**
  - **Overview:** what is left to do.
  - **Edit:** the text and its details.
  - **Preview:** the text as it will be printed.
  - **Versions:** the history of the whole standard.
  - **National choices:** a table of countries and places.
- **Right: what others say about the selected part.**
  - **Comments:** the committee comments.
  - **Earlier drafts:** how this paragraph read before.
  - **Observations:** remarks and proposed texts.
  - **National:** the choices of the countries.

Select a paragraph in the tree, and all panels show that paragraph. Select a clause, and they show the
clause and everything inside it. Select the first line of the tree to see the whole standard.

You can drag the borders between the columns. **View › Usual widths of the columns** puts them back.
**F9** hides or shows the right column. **View** also switches between the light and the dark theme, or
follows your system.

At the bottom right, the status bar says **Numbering OK**, or how many numbering issues there are, such as
two paragraphs with the same number. Click it to go to each issue. Issues never block your work.

## 4. Start a document

![The start page](start.png)

The start page offers three ways to begin, and lists your recent documents. You can also drop files on
the window at any time.

### Import the files of a standard

This is the usual way. Click **Import**, or **File › Import › Several files in one step…**. Then add all
the files you have for one standard: its drafts and the tables with the comments on them.

![Importing several files](import.png)

normia reads each file and fills in the table:

- **Last saved:** the date the file was last saved. The drafts are put in this order.
- **What it is:** a version of the text, or a comment table. Correct it if normia is wrong.
- **Name:** how the version or the round is called in normia. Short names are easier to read.
- **Tracked changes:** for a draft with tracked changes, the text **before them** or **with them**.
  Comments usually refer to the text as it was sent out, which is often the one before the changes.

Click **Import**. The most recent draft becomes the current text, and the earlier ones are kept as
versions. Each comment table is attached to the draft it was written for, which normia finds from the
passages the comments quote.

A report then opens beside the window. Its first lines say what was done with each file. The other lines
are places to compare with the source, such as a paragraph that was hard to read. Click a line to go
there. The report stays open, so you can work through it point by point. The same places are also marked
with the tag `import-check`, and counted in the **Overview**.

Drafts are read from **Word** files (`.docx`). Comment tables can be **Word or PDF** files. A PDF table
must have lines drawn around its cells. Scanned pages cannot be read.

### Other ways to start

- **New** gives an empty standard to write from scratch.
- **Open** opens a normia document (`.json`).
- **File › Import › Draft from Word…** imports one draft alone.

## 5. Write and edit the text

### The editor

Select an article in the tree and choose **Edit**. The upper part is the **published text**:

- **Number** of the paragraph, such as `3`. The full reference, such as 2.1(3), is built from the clause.
- **Title**, which is optional.
- **Text** of the paragraph.
- **Notes** published with the paragraph.

The lower part, **For drafters, not published**, holds:

- **Tags**, separated by commas, to find related paragraphs with the search field.
- **Rationale:** why the paragraph says this, and its sources.

For a clause you edit its number and title. For the first line of the tree you edit the code, title,
edition and language of the standard.

Everything you type is kept at once. There is no OK button.

### Formulas, symbols and layout

The buttons above the text help with what is hard to type. Select some text first to put it inside.

| Button | Inserts | Example | Shows as |
|---|---|---|---|
| xₐ | A symbol with an index | `$f_{y}$` | *f*<sub>y</sub> |
| x² | A symbol with an exponent | `$t^{2}$` | *t*² |
| a/b | A fraction | `$\frac{a}{b}$` | a over b |
| √ | A root | `$\sqrt{t}$` | √t |
| (1) | A numbered formula on its own line | `$$s = 0,8\,s_{k}$$ (2.1)` | the formula, with (2.1) at the right |
| • | A list item | `- first item` | a bullet |
| B | Bold text | `**shall**` | **shall** |
| αβγ ≤ | Greek letters and signs | `α`, `≤`, `°` | the same |

Formulas stand between `$` signs inside a sentence, or between `$$` on their own line. They use the
LaTeX way of writing mathematics. You do not need to know LaTeX: the buttons write it for you, and the
**Preview** shows the result. If a formula has a mistake, the preview shows its source in red instead of
hiding it, so you can correct it.

Tables are written with `|` between the cells, one row per line, and a line of `---` under the heading:

```
| Steel | f_y in MPa |
|---|---|
| S235 | 235 |
```

In a table, `||` merges a cell with the one on its left, and `^^` with the one above.

### Pictures

**Edit › Insert picture…** adds a PNG, JPEG or SVG picture to the selected article. It appears in the text
as `![Picture](picture:…)`. Do not change that line: it is how the text points to the picture. The picture
is stored inside the document, so the document stays one single file.

### The preview

![The preview of a clause](preview.png)

**Preview** shows the selected paragraph, clause or the whole standard as it reads in print, with its
formulas, tables and pictures.

### Change the structure

| To | Use |
|---|---|
| Add a paragraph after the selected one | **Add article** (Ctrl+Enter) |
| Add a clause after the selected one | **Add section** (Ctrl+Shift+Enter) |
| Add a subclause inside the selected clause | **Add subsection** |
| Move a part up or down among its neighbours | **Edit › Move up** and **Edit › Move down** (Alt+Up, Alt+Down) |
| Delete a part and everything inside it | **Edit › Delete…** (Ctrl+Delete) |

The same commands are in the menu you get with a right-click on the tree. A new part gets no number:
give it one yourself.

### Undo, go back

**Undo** (Ctrl+Z) and **Redo** (Ctrl+Y, or Ctrl+Shift+Z) work for every change of the document, up to 100
steps. This includes imports, deletions and decisions on comments.

**Back** and **Forward** (Alt+Left, Alt+Right) take you to the paragraphs you visited, as in a web
browser. They change nothing in the document.

## 6. Committee comments

### Import a comment table

Use **File › Import › Comment table from Word or PDF…**, or add the table to the import of several files
(section 4). normia reads tables in the usual CEN template, with eight columns:

- member body and comment number;
- line number;
- clause;
- paragraph, figure or table;
- type of comment;
- the comment;
- the proposed change;
- the observations of the secretariat, with the decision.

If the document has several versions, normia asks which draft the comments are about. It proposes the one
in which it found most of the quoted passages.

At the end it tells you how many comments were placed exactly. It also says how many places and decisions
you should check.

The decision is read from the code at the start of the observations, or from words such as "Accepted"
or "Rejected". Colours in the table are never used to decide.

| Code | Meaning | Decision in normia |
|---|---|---|
| (1) | Fully accepted | Accepted |
| (2) | Accepted with changes | Partly accepted |
| (3) | Rejected | Refused |
| (4) | Clarification needed | Open |
| (5) | Implementation decided by the subcommittee | Accepted |
| (6) | Under discussion in the working group or subcommittee | Open |

When normia cannot tell, the decision is **to check**.

### Another copy of the same table

Comment tables are often sent several times, with more answers each time. Import the new copy in the same
way. normia recognises the same comments and updates their decisions. The earlier decisions are kept in
the history of each comment.

The order of import does not matter: normia uses the date on which each file was saved. A copy without
answers, such as the PDF of a ballot result, never replaces an answer you already have.

### The Comments panel

![The Comments panel](comments.png)

The panel lists the comments on the selected part and on everything inside it. Select the first line of the
tree to see all of them. The list above it filters by decision, or shows lists that cover the whole
document:

- **Place to check:** comments whose paragraph normia could not find with certainty.
- **On text that is gone:** comments on an earlier draft whose paragraph no longer exists.
- **Accepted, but the text is unchanged:** accepted comments that seem to have been forgotten. For
  comments on the current text, this is the list of what is still to be done.

Below the list you see the selected comment in full:

- the proposed change and the observations of the secretariat;
- the place as it was written;
- the earlier decisions;
- the table and the file it came from.

If the comment is about an earlier draft, the passage it was written on is shown too.

At the bottom:

- **Decision:** correct the decision if normia read it wrong.
- **Place on:** to move a comment, select the right paragraph in the tree, then click this button.
  Double-click a comment to go to its paragraph.
- **Follow-up › Make an observation:** turns the comment into an observation (section 8). A refused comment
  becomes a need for the 3rd generation.

## 7. Versions and earlier drafts

A version is a complete state of the text, as in a history of drafts. Each version is kept in full, and
the changes between versions can always be shown.

### When a new draft arrives

Use **File › Import › Newer version from Word…**. normia asks for two names: one for the present text,
which becomes an earlier version, and one for the new draft.

The new draft becomes the current text. normia recognises each paragraph in the new draft, even if it was
moved or renumbered. Rationale, tags, observations and national choices then go along with their paragraph.
Comments stay with the version they were written for. The report lists the paragraphs that changed so much
that you should check that normia recognised them correctly.

### An older draft you find later

Use **File › Import › Earlier draft from Word…**. The draft is put into the history at its place in time,
by the date the file was saved.

### Keep the present text

Before a large edit, or when you send the text out, use **File › Save as a version…**. Give it a name and a
few words on what changed.

### The Versions tab

![The history of the standard](versions.png)

**Versions** in the centre lists all versions, newest first. Select one to see what changed since the one
before: new, changed, renumbered and removed parts. **Changes in Word…** writes these changes to a Word
report, with the comments that were made on the old text.

**Reasons of this change…** links a change to the comments and observations that led to it. normia proposes
the comments made on that paragraph, and you tick the right ones. A comment then shows the change it led to.

### Earlier drafts of one paragraph

![A paragraph in its earlier drafts](earlier_drafts.png)

**Earlier drafts** on the right shows the selected paragraph in each draft, with the words added and removed.

If normia matched two paragraphs that are not really the same, use **Not the same paragraph** to separate
them.

### Where each text came from

Every import records the file it came from. This applies to the current text, each version and each copy
of a comment table. The **Source** line in the Versions tab shows it, and
**File › Sources of this document…** lists all of them.

![The sources of a document](sources.png)

For each file normia records:

- its name, the date it was last saved and its size;
- its **fingerprint**: a long code computed from the content of the file, which is the same only for the
  very same file;
- when it was imported and by which version of normia;
- the choices made, such as the text before the tracked changes;
- what the import reported.

Only the name of the file is kept, not its folder, because folder names belong to one computer and would
travel with every copy of the document. The file itself is not copied into the document.

To find the file again, select it and click **Find the file in a folder…**, then choose a folder. normia
looks in that folder and all its subfolders for the file with the same fingerprint, even if it was renamed.

Parts imported before normia recorded the sources show **not recorded**. Import them again to record their
source.

## 8. Observations and proposed texts

An observation records something noticed about the text after it was written. It might be a reader's
question, an error found in use, or a need for the next generation.

![The Observations panel](observations.png)

### Record an observation

Select the paragraph, clause or the whole standard, and click **New observation** (Ctrl+Shift+O). Then
fill in:

| Field | Choices |
|---|---|
| Kind | Error, ambiguity, caveat, need, question |
| For | Corrigendum, amendment, 3rd generation, national annex, undecided |
| State | Open, under discussion, settled, rejected |
| Author, date, source | Free text, such as "Letter from the owners" |

The large field holds what is wrong, unclear or missing, and why. The list at the top filters by state or
purpose. **Move to** attaches the observation to another part: select that part in the tree first.

### Propose a new text

For an observation on one article, click **Propose a new text…**. Write the new wording on the left, and
the changes from the current text appear on the right as you type.

![Writing a proposed text](proposal.png)

If the article is edited after the proposal was written, the proposal is marked as outdated. You then
compare the two texts before going on.

### Put the proposal into the text

When the proposal is agreed, set the state to **settled** and click **Put into the text**. The article takes
the new wording. The observation keeps the old text, so that it still appears in the corrigendum.

**Edit › Put all settled proposals into the text** does this for all of them at once. A proposal that no
longer fits the text is left out.

The whole cycle is:

```
comment → observation → proposed text → put into the text → version → corrigendum
```

## 9. Reports

The **Reports** menu writes Word files, with formulas you can still edit in Word:

| Report | Content |
|---|---|
| Corrigendum draft | Place, old text, new text and reason, in the order of the paragraphs |
| Amendment draft | The same, for observations meant for an amendment |
| Points for the 3rd generation | Open needs and caveats, clause by clause |
| Points for the national annexes | Observations meant for the national annexes |
| All open observations | Everything that is not settled or rejected |

Rejected observations are left out. Observations without a proposed text are listed at the end.

The **Overview** tab also gives a picture of the work:

- what is left to do, with each line leading to the place where you do it;
- the comments by clause;
- the comments by member body.

![The overview](overview.png)

## 10. National annexes

The national annexes of all countries are kept in the document of the standard. A national choice belongs
to its paragraph and follows it when the paragraph is renumbered.

### Set up

1. **National annexes › Add a country…** asks for the country, the code of its annex (such as
   SN EN 1234-1/NA), its title, edition and introduction. **Name and introduction…** changes them later.
2. **National annexes › Find the places open to national choice** marks the paragraphs that mention a
   national annex, and the informative annexes.
3. Any other place can be marked by hand with **This part is open to national choice** in the **National**
   panel.

### Make a choice

![National choices beside the text](national.png)

Select a marked paragraph, choose the country at the top of the **National** panel, and fill in:

- the **choice**: for a paragraph, recommended value kept, national choice or additional information; for
  an annex, normative, informative or not applicable;
- the **national text**;
- the **reasons**, which are not published.

**Add national information here** adds information to any part, even one that is not open to national
choice.

A choice remembers the text of the standard it was made for. If that text changes, also through a new
version, the choice is marked **to check** and the changes are shown. When the choice is still right, click
**Checked: the choice is still right**.

**National choices** in the centre shows every place open to national choice, with one column for each country.

![All countries at a glance](national_choices.png)

### Work with a country

- **Send an annex to its country…** writes a normia file with the text of the standard and that one annex.
  Comments, observations, rationale, tags, earlier versions, the sources and the other countries are left
  out.
- **Take a returned annex…** reads the file the country sends back. normia shows what is different, and takes
  it over after you confirm.
- **Annex in Word…** writes the annex of one country. **Overview of the countries in Word…** writes the table
  of all countries.

## 11. Export

**File › Export…** (Ctrl+E) writes the standard to another format.

![Export](export.png)

| Format | Use |
|---|---|
| Word | To pass the text on to the official editing. Real headings, tables and formulas you can edit. |
| PDF | To read and to take to meetings. Contents, bookmarks and page numbers. |
| Markdown | To compare texts or publish them on a website. The pictures go into a folder beside the file. |
| JSON | Exchange and archive. |

Only the published text is exported:

- Comments, observations and tags are never part of an export.
- The rationale is added only if you tick **Add the rationale, for drafters only**.
- **With the national annex of** puts the choices of one country below the paragraphs they belong to,
  which gives one consolidated text.

## 12. Files, safety and confidentiality

- **One document is one file**, with the extension `.json`. It holds everything:
  - all versions;
  - comments and observations;
  - national annexes;
  - pictures.

  Copy it, mail it or keep it in a shared folder like any other file.
- **Save** with Ctrl+S, **Save as** with Ctrl+Shift+S. A star in the title bar means that there are unsaved
  changes, and normia asks before closing a document with unsaved changes.
- A file is written in full or not at all, so a crash while saving cannot damage it.
- normia opens files made by older versions of normia. A file made by a newer version is refused with a
  message: install the newer normia.
- **normia sends nothing over the network.** Your documents stay where you save them.
- Standards are copyrighted by CEN, ISO and the national bodies, and committee papers are confidential.
  Share normia files only with people who are allowed to see their content.
- normia remembers the size of its window, the widths of the columns, the theme and the recent documents.
  It keeps these on your computer, never in your documents.

## 13. Keyboard shortcuts

On macOS, use Cmd in place of Ctrl.

| Keys | Action |
|---|---|
| F1 | This manual |
| Ctrl+N | New document |
| Ctrl+O | Open |
| Ctrl+S | Save |
| Ctrl+Shift+S | Save as |
| Ctrl+E | Export |
| Ctrl+Q | Quit |
| Ctrl+Z | Undo |
| Ctrl+Y or Ctrl+Shift+Z | Redo |
| Ctrl+F | Search in the tree |
| Alt+Left, Alt+Right | Back to the paragraphs visited, and forward again |
| Ctrl+Enter | Add article |
| Ctrl+Shift+Enter | Add section |
| Alt+Up, Alt+Down | Move the selected part up or down |
| Ctrl+Delete | Delete the selected part |
| Ctrl+Shift+O | New observation |
| F9 | Hide or show the right column |

## 14. When something goes wrong

| Message or problem | What to do |
|---|---|
| "This PDF file cannot be read" | The file is damaged or locked with a password. Ask for another copy. |
| A PDF is refused as "scanned" | It contains pictures of pages instead of text. Ask for the Word file. |
| "Drafts can only be imported from Word so far" | Ask for the draft as a Word file. |
| "No comments were found" | The table does not follow the usual template with eight columns. |
| A formula looks wrong after an import | Compare it with the source and correct it in the editor. Formulas of the old Equation Editor are imported as pictures. The report lists signs that normia could not translate. |
| Many comments have "Place to check" | Check that the comments were attached to the right draft. The import proposes the draft in which most of the quoted passages were found. |
| The right column has disappeared | Press F9, or use **View › Comments and follow-up beside the text**. |
| The columns are too narrow | **View › Usual widths of the columns**. |

## 15. Not possible yet

These are planned:

- a shared database for a whole committee, with proposals that the convenor accepts or refuses;
- importing drafts from PDF;
- following "see comment …" references between comments, and reading the votes of a ballot;
- the CEN Word template for exports;
- other languages of the interface, French first.
