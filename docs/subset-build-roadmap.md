# Roadmap: collections (many divisions of one document, each built as its own output)

**Status (2026-11-29): the work is narrowed to SCORM.** A target with
`divisions="..."` builds each division it names as an HTML page or SCORM package of
its own. That route is the one being finished, because people are waiting to test
it. Building divisions as PDF or
LaTeX also exists on the branch, but as a draft that is on hold: see "Change of
course" below. The earlier spike was a runnable project in `docs/subset-spike/`,
removed after the feature merged (it is still in commit `04f6728`).

This replaces the plan of 2026-07-12 (wrap one division in an empty `article` and
build that). The section "What changed from the July plan" records what was dropped
and why.

## Goal

From one PreTeXt document, build a set of outputs, one per chosen division, in a
single target.

- **Weekly exercise sets.** Course materials hold a single-page exercise set for
  each week. A "SCORM collection" target gives one zip holding a SCORM package per
  set, each ready to upload to an LMS so students get credit.
- **Exams and quizzes.** A document holds every exam and quiz for the term. A PDF
  collection target gives one PDF per exam, so page numbers do not run on.

Each piece must look like its own thing: its own title, no title page left over
from the parent document.

It must work in PreTeXt.Plus, which builds through the CLI's Python API
(`Project().new_target(...).build()`) with a publication file. So the feature is
configured by target attributes and the publication file, never by command-line
flags alone.

## Picking this up

State on 2026-11-29, on the `collections` branch:

- **SCORM and HTML are the supported route.** Oscar loaded the packages from the
  test document into an LMS and they display. Whether scores reach the gradebook
  has not been confirmed.
- **PDF and LaTeX are a draft on hold.** The code stays, the CLI warns when it is
  used, and the CHANGELOG and schema say so.
- **The test document** is `projects/collections-course` in the `pretext-testing`
  repository: the `course` template plus three homework worksheets of interactive
  exercises, with its own `project.ptx`. Build it with this branch's CLI.
- **Next:** the open items under "Getting SCORM right" below, then PreTeXt.Plus
  and the Guide.
The tests run against whichever core the CLI is using. On 2026-11-29 that was a
linked checkout at `f6d4b762d`; on 2026-11-28 it was the pinned `34afc80`.

If the CLI reports a missing file under `~/.ptx/<version>/core`, the bundled core is
older than `CORE_COMMIT`: run `uv run python scripts/fetch_core.py`, and
`scripts/symlink_core.py` again if core is linked.

## Change of course (2026-11-29)

An adversarial review on 2026-11-28, and a test document made from the `course`
template, changed three things.

### Numbering: each piece starts afresh

Decision 3 below says a piece keeps the numbers it has in the whole document. In
the test document that looks wrong. The `course` template numbers everything at
level 0, so there is one run of numbers across the whole course, and Homework 3,
built alone, shows its only table as "Table 2".

What Oscar wants: **each piece can stand on its own**, with numbers that start
over inside it, as if the division were the root of the document.

**Built 2026-11-29, and made the default for HTML the same day** at Oscar's
word. The attribute `division-numbering` chooses: `restart` (the default on an
`html` target) or `document` (keep the whole document's numbers, the only choice
and so the default on `pdf` and `latex`).

```xml
<!-- numbered afresh -->
<target name="homework" format="html" compression="scorm" divisions="worksheet"/>
<!-- the whole document's numbers -->
<target name="homework-as-in-book" format="html" compression="scorm"
        divisions="worksheet" division-numbering="document"/>
```

What `restart` does:

- The division has no number of its own ("Worksheet Homework 3", "Section Exam 2").
- Divisions inside it count from 1. A chapter built alone has "Section 1" and
  "Section 2", not "3.1" and "3.2".
- Blocks, equations and footnotes count from 1, and their numbers lose the parts
  that named the division and its ancestors: "Table 1" for "Table 5.3.1", and in
  that chapter built alone, "Theorem 2.1" for "Theorem 3.2.1".
- The publication file's numbering levels still decide where counting starts
  over, read as they are in the whole document.
- **A reference that leaves the division shows the target's number in the whole
  document**, since that target is not on the page to be renumbered. A reader can
  match it against the course site, but it does not belong to the page's own
  scheme: a chapter built alone can say "Theorem 1.1.1" of an outside theorem
  beside its own "Example 1.1". This is the tension noted when the question was
  opened, and it is not resolved. Showing the target's title in place of its
  number is one way out.

How it works. An earlier note here said this would mean repeating core's numbering
rules in the CLI. That was wrong. Core numbers a document in the last two passes
of its assembly, `augment` (levels and division numbers) and `serial-stamp`
(blocks, equations, footnotes), and both go only by where an element sits in the
tree they are given. So `cli-division-restart.xsl` runs those same two passes
again on the pruned tree:

- The copy of the division drops the numbers stamped on the full document.
- An override of `augment` makes the division and each ancestor count for
  nothing: no number of its own, none handed down. Levels are kept.
- The two passes are begun exactly as core's assembly begins them, and `$root` is
  the result.
- One named template of core's, `block-structure-number`, is replaced. It cuts
  or pads the number a block builds on to the publication file's level; the
  replacement shortens that by the number of parts the division's own number
  had. This is the one place core's logic is copied, about twenty lines, and it
  must be kept in step with `pretext-numbers.xsl`.
- All of this is in a stylesheet of its own, `cli-division-html-restart.xsl`,
  which imports the usual one. With `document` numbering nothing of it is
  loaded.

The passes are the same in core at `34afc80`, `799363b` and `f6d4b762d`.

Not done:

- **PDF and LaTeX.** `restart` is refused there. It may turn out to be the better
  base for the PDF route when that is taken up, since LaTeX's own counters start
  from nothing too.
- **Core.** Doing the cut inside core's assembly, before the numbers are stamped,
  would remove the need for any of this. Still worth raising upstream.

### PDF and LaTeX are on hold

The code for building a division as PDF or LaTeX stays on the branch as an
experimental draft. It is labelled as such in four places: a warning each time
such a target is built (`Target._warn_if_division_draft`), the CHANGELOG, the
manifest schema, and the head of `cli-division-latex.xsl`. Its tests still run.

What is known to be wrong with it:

- A division inside an appendix prints "0.1" where the number is "A.1", and its
  blocks and equations follow. The ancestor's number is a letter, so no LaTeX
  counter is set, and nothing switches LaTeX to appendix numbering. A division
  inside a part with Roman numerals takes the same path (not built to check).
- Footnote numbers restart.
- A collection built with `latex-source="yes"` or `--latex` keeps the LaTeX source
  of its last division only, since every division writes `main.tex`.
- A cross-reference to a target outside the division can lose a parameter on its
  way to core: `cli-division-latex.xsl` falls back with `xsl:apply-imports`,
  which does not pass parameters on in libxslt (checked 2026-11-29).

### One attribute: `divisions`

The first draft had two attributes, `division` for one and `collection` for many.
They are now one, `divisions`, decided 2026-11-29. **The "as built" sections further
down were written before the merge and still use the old names**; this section and
"Configuration" are current.

- **What it holds.** Words separated by spaces. A word that is a kind of division
  (`chapter`, `section`, `subsection`, `subsubsection`, `worksheet`, `handout`,
  `exercises`, `reading-questions`) selects every division of that kind that has an
  `xml:id`. Any other word is the `xml:id` of one division. No `#` is needed; a `#`
  before a word still forces it to be read as an `xml:id`, for the rare one that is
  also the name of a kind.
- **Always a set.** Whether it selects one division or forty, the target makes one
  output per division, named for the `xml:id`: `hw-01.zip`, or a directory `hw-01/`
  for HTML that is not compressed. The layout can be read off the manifest and does
  not change when a second division is added.
- **`output-filename` always names a zip of all the outputs**, and must end in
  `.zip`. A single output can no longer be given a name of its own.
- **A page that lists the divisions.** For HTML that is not compressed, the
  target's directory gets an `index.html` linking to each division by title, so
  `pretext view` has something to open.
- **Not for standalone targets**, which have no output directory to hold a set.
- **Assets are generated for the whole document**, once, and the record of what
  was generated is saved, so a second build does not regenerate.
- **A new kind is a small risk.** If a kind is added later (`project`, say), a
  document with an `xml:id` of that name would change meaning. The `#` is the way
  out.
- **Where the code is.** `Target.selected_divisions` reads the attribute,
  `Target._build_divisions` loops, `Target._piece_target` makes the copy of the
  target that builds one division (its `_division` is set, never from a manifest),
  `utils.bundle_divisions` makes the zip and `utils.write_divisions_index` the page.

### Standalone targets are a different thing, and stay

Noted by Oscar on 2026-11-29, so the two are not confused again.

A standalone target (`standalone="yes"`, built with
`pretext build <target> -i path/to/file.ptx`) exists so that a **one-off document
can be built without setting up a whole project**. That purpose is untouched by
`divisions`, and standalone targets are not being replaced.

How the two differ:

- A standalone target builds **a file**, which must be a complete `<pretext>`
  document. It sees only that file, so numbers start at 1 and a reference to
  anything elsewhere is broken.
- A `divisions` target builds **pieces of the project's document**. A piece keeps
  the document's macros, numbers and cross-reference text.
- The two cannot be combined: a standalone target with `divisions` is refused.

One thing found while comparing them: the `course` template offers standalone
`pdf` and `scorm` targets, but its worksheets are bare `<worksheet>` files that
`main.ptx` includes, not complete documents. Building one standalone
(`pretext build scorm -i source/homework/homework-03.ptx`) fails: core cannot tell
the document type, and the zip holds no page. Standalone works there for the
slide decks, which are complete documents.

**A project for another time:** give authors a standalone-like way to "build this
one division", made with `divisions` underneath. Today that takes a target in the
manifest naming the one `xml:id`. The wish is for something as quick as the
standalone command, where the author names a division (or perhaps the file that
holds it) and gets that division built from the whole document, with no target
written for it. Nothing is designed. Questions it would raise: how the division
is named on the command line (the idle `-x` option is one candidate), which
target supplies the format and publication file, and where the output goes.

### Slideshows are a later goal

A collection of slideshows should be supported eventually: a course keeps its
slide decks in one source and one target builds a deck per class meeting or week.
Nothing is designed. Starting points:

- The format would be `revealjs`, whose output is one HTML file, so each piece is a
  file named for its division, as a PDF is.
- A `slideshow` is divided into `section`s that hold the `slide`s, so the natural
  piece is one `section`, with its title on the title slide.
- The `course` template now keeps each deck in a file of its own and builds it
  with a standalone target (`pretext build slides -i source/slides/...`). A
  collection would replace that with one target.
- It needs a third division stylesheet, importing core's `pretext-revealjs.xsl`,
  and `revealjs` added to the formats that allow `divisions`.
- Slides are not numbered, so the numbering question does not arise.

### Getting SCORM right

Fixed on 2026-11-29, each with a test in `tests/test_project.py`:

- **A cross-reference with several targets.** A list (`ref="a b"`) or a range
  (`first`, `last`) with a target outside the division made core's placeholder
  text and a failed build. Now it shows its usual text, unlinked. Core makes the
  text from the `xref` as it stands in the full tree. In a list that mixes targets
  inside and outside the division, none is linked.
- **A division with no title** (an `exercises`, say) gave an empty page title, an
  empty banner, and an empty title in the SCORM manifest. The document now takes
  the division's default title ("Exercises").
- **Heading levels.** The division's heading was an `h6` whatever its depth. It is
  now an `h2`, directly under the `h1` of the banner.
- **The zip of all the outputs** must be named with `.zip`; any name was accepted.
- **Uncompressed HTML collections** can have an `output-filename` too, and get a
  zip holding a directory per division. The validator used to refuse it.
- **`-x`** was silently ignored. It is still ignored, but the CLI says so.
- **A zip from an earlier build** is removed before the divisions are built, so a
  failed build cannot leave an old one looking current.
- **Clearer errors** for an `xml:id` written without its `#`, and for commas.
- **The manifest identifier of a template course.** The `course` template has no
  `document-id` and no `xml:id` on its `book`, so every such course got
  `ptx-main-<division>`. The document is now named by a slug of its title when it
  has neither (`ptx-collections-test-course-hw-01`). Changing the title changes the
  identifier, so a course that will be re-uploaded should set a `document-id`.

Still open:

- **Scores in a real LMS.** The packages display; a score arriving in the
  gradebook, and a re-upload being recognized as the same package, are unchecked.
- **Every package carries all of `external/` and `generated/`.** A file used only
  by another division is in every piece. That is wasted size for homework and a
  disclosure problem for quizzes. Proposed: carry only the external files the
  division names by `@source`, and document the rest.
- **Front matter is dropped**, so a piece has no author, copyright or license
  line. Fine for homework; for a chapter of a licensed book the attribution goes
  missing.
- **A failure stops the collection** at the first division that fails. Building
  the rest and reporting at the end may serve better.
- **Nothing tells a caller what was built.** `build()` returns nothing. An index
  file (division, title, file) would serve PreTeXt.Plus and bulk upload.
- **Outputs of divisions that no longer exist** stay in the output directory
  until a build with `-c`.
- **The page inside a package** is named for the document root, which is
  `root-1-2.html` when the root has no `xml:id`. Harmless, since `index.html`
  leads to it.
- **`pretext deploy`** has not been tried with such a target, and `pretext view`
  only by building the page it opens, not by running it.
- **Assets for the whole document** are generated even when one division is
  selected, which is slow the first time on a large book.

## Phase 1 as built

**On hold as of 2026-11-29: an experimental draft.** See "PDF and LaTeX are on
hold" above for what is known to be wrong.

A target in the manifest, or `Project.new_target(...)` in Python:

```xml
<target name="exam1" format="pdf" division="exam-one"/>
```

- **Where the code is.** The stylesheets ship in `pretext/resources/division/`.
  `utils.copy_division_xsl` places them beside a copy of core's XSL at build time.
  `Target.build` applies them when `division` is set, and `Target.check_division`
  rejects an `xml:id` that is missing or is not a division.
- **Formats.** `latex`, and `pdf` by the `latex` method. (Phase 2 added `html`.)
  Anything else is rejected when the target is created.
- **Output name.** `<xml:id>.pdf` or `.tex`, unless `output-filename` is given.
- **Assets.** Only the division's assets are generated, and they are the same files
  the whole document uses.
- **A target's own `xsl`** still applies: the division stylesheet imports it in
  place of core's.
- **Numbers are exact in the PDF**, not only for divisions. See the next section.
- **An article prints no title block**, since the division's heading already shows
  the title.

Tests are in `tests/test_project.py` (search for "division"), using the example
project `tests/examples/projects/division`.

## Phase 2 as built

```xml
<target name="week1" format="html" compression="scorm" division="ws-week-one"/>
```

- **Formats.** `html`, with or without `compression`, but not on the Runestone
  platform. Without `compression` the output is a directory, as for any HTML
  target, which is the easy way to look at a division in a browser.
- **One page.** The division is a single page whatever chunking the publication
  file sets, with no table of contents, no search, and no previous, next or up
  buttons. The stylesheet is `cli-division-html.xsl`.
- **Package name.** `<xml:id>.zip`, unless `output-filename` is given.
- **The CLI makes the zip itself**, where core would otherwise
  (`Target._build_division_package`, `utils.package_division_html`). That is where
  the next two points happen.
- **Manifest identifier.** `ptx-<document>-<division>`, where the document is
  named by `docinfo/document-id`, else the root's `xml:id`, else a slug of its
  title, else the source file name. It is the same on every build.
- **Size.** About 2 MB for the test worksheet, down from 10 MB. Files in `_static`
  that do nothing in a package are left out: JavaScript source maps, and the
  compressed twin (`x.js.gz`) of any file that is also there uncompressed. Those
  were 18 of the 25 MB.
- **Checked in a browser:** the trimmed package opens from `index.html`, its
  multiple-choice exercise grades, the SCORM script starts and counts the gradable
  questions, and there are no script errors.

Not done, on purpose: **generated assets are not pruned.** A package carries the
whole generated folder. Finding the files a page uses by scanning it is unsafe,
because core's WeBWorK script builds those paths in JavaScript. A project whose
other divisions have never been built only has the division's own assets, so the
problem shows up in projects that also build the whole document.

## Phase 3 as built

The two user stories, as targets:

```xml
<target name="assignments" format="html" compression="scorm"
        collection="worksheet" output-filename="assignments.zip"/>
<target name="exams" format="pdf" collection="#exam1 #exam2 #final"/>
```

- **What `collection` holds.** Words separated by spaces. A plain word is a kind
  of division, and selects every one that has an `xml:id`. A word starting with
  `#` is the `xml:id` of one division. They can be mixed; a division selected
  twice is built once. Divisions are built in document order.
- **Each division is built as `division` would build it**, and named
  `<xml:id>.pdf`, `.tex` or `.zip`. Uncompressed HTML is a directory, so each
  division gets a directory named for it.
- **One zip of everything** is made when the target has an `output-filename`,
  which names that zip. The individual outputs stay beside it. Without an
  `output-filename` there is no zip, only the individual outputs.
- **Refused, before anything is built:** a `#` id that does not exist or is not a
  division; a kind that selects nothing; a zip name equal to one of the outputs;
  `collection` together with `division`; a standalone target.
- **A division with no `xml:id`** cannot be selected by kind, since there is
  nothing to build it by or name it with. It is skipped with a warning that gives
  its title.
- **Work done once, not per division:** parsing and checking the source, cleaning
  the output, and generating assets (for the whole document).
- **Where the code is.** See "One attribute: `divisions`" for the present names.

Known cost: **each division is a full conversion of the whole document.** The cut
happens inside the conversion, so forty worksheets means forty passes of core's
assembly over the book. On the small test book a SCORM package takes about three
seconds. On a large book this will be slow, and is the main reason to move the
cut into core eventually, where one pass could write every division.

## LaTeX numbering: what core offers, and what Phase 1 does

Oscar recalled talk of core doing the numbering for LaTeX itself. As of core
`f560a2b52` there are two related features, and neither is that switch:

- **`debug.numbering.check`**, a string parameter. Set to `yes`, the LaTeX output
  compares PreTeXt's number with LaTeX's own for every division and block, and
  writes a warning to the LaTeX log on a mismatch. It checks; it does not change
  what is printed.
- **`$b-latex-hardcode-numbers`**, a stylesheet variable that only the solutions
  manual turns on. It prints PreTeXt's number for figures, tables, lists and
  listings. It does not cover headings or theorem-like blocks, so on its own it
  cannot make a single division's PDF right.

The groundwork is there (every number is stamped on the tree during assembly), but
LaTeX still counts for itself. So Phase 1 sets LaTeX's counters from the stamps,
once, where the division begins:

- each ancestor's division counter, to the ancestor's number;
- the division's own counter, to one less than its number;
- the equation counter and each block counter (core has at most five), to one less
  than the number of the first item in the division that uses it.

The numbering check is the test for this. `test_division_pdf_numbers_match` builds
PDFs with the check on and fails on any warning. With the counter setting disabled
the same test fails, so it does detect drift.

Footnote numbers are not handled.

## Decisions (2026-11-22)

1. **The collection is defined on a target in the project manifest.** The
   publication file keeps deciding how each piece looks.
2. **The cut is made in the fully assembled source**, after versions are resolved,
   identifiers assigned, and numbers stamped.
3. **A piece keeps its numbers from the full document by default** ("Worksheet 2.2",
   "Theorem 3.1.2"). Publication settings can already suppress division numbers
   where an author wants none. Restarting at 1 everywhere is not the default.
   *Reopened 2026-11-29*: Oscar would now rather each piece stand on its own, and
   since 2026-11-29 that is the default for HTML. See "Numbering: each piece starts
   afresh". `division-numbering="document"` keeps the numbers.
4. **The document title of a piece is the division's title.** It shows in the HTML
   banner and in the SCORM manifest, so packages are easy to tell apart in an LMS.
   A theme that hides the banner handles the case where no banner is wanted.
5. **CLI only for now.** Moving the cut into core is welcome later but nothing here
   waits on an upstream change.
6. **No new root element and no new converter stylesheet in core.** Splitting is a
   publishing decision, not an authoring structure.

## How it works

Core's assembly ends by stamping numbers onto every numbered element as attributes
(`@pi:struct`, `@pi:serial`, `@pi:level`; the `serial-stamp` pass in
`pretext-assembly.xsl`). The converters read those stamps (`pretext-numbers.xsl`)
and take their input tree from three variables: `$root`, `$docinfo`,
`$document-root`. Core's own comment above those variables says a conversion may
override them, and the braille conversion does.

The CLI supplies a small stylesheet that imports the normal converter and overrides
those three variables with a pruned copy of the final tree:

- `docinfo` is kept whole.
- The document root (`book` or `article`) is kept, with its `title` replaced by the
  division's title.
- Each ancestor between the root and the division is kept as an empty shell: its
  attributes, its title, and only the child that leads to the division.
- The division is copied whole.
- Everything else is dropped.

Keeping the ancestors matters. Core decides many things by `parent::` and
`ancestor::` tests (which LaTeX environment a worksheet uses, how exercises are
numbered), and a division moved directly under the root breaks them.

Two more pieces make the output right:

- **Ancestors render as nothing.** A template in the importing stylesheet matches
  the shell ancestors and only passes through to the division.
- **Cross-references that leave the division** are marked during the copy. When
  rendered, they show their usual text ("Theorem 1.1.1"), worked out from the
  target in the full tree, with no link.

LaTeX needs one extra step, because LaTeX numbers headings and blocks with its own
counters. Each shell ancestor sets its counter to its stamped number, and the
division's counter is set one short of its number.

Because every piece is built from the same unmodified source file, generated assets
are made once for the whole document and shared by all pieces. There is no staged
copy of the source and nothing is assembled twice.

## Spike results (2026-11-22)

Run with the development CLI linked to the core checkout at `f560a2b52`, on a
three-chapter sample book (`docs/subset-spike/source/main.ptx`, since removed)
and an article-rooted copy of it. Pieces tried: two worksheets and a section.

| Check | Result |
|---|---|
| PDF of one worksheet from a book | One page. Heading "2.2 Week 1 Exercises", "Figure 2.2.1", no title page. |
| PDF of one section from a book | "3.1 Exam 1", "Example 3.1.1", "Theorem 3.1.2". |
| Reference to a theorem outside the piece | "Theorem 1.1.1" as plain text in PDF and HTML. A reference inside the piece stays a live link. |
| SCORM package of one worksheet | Builds. Manifest title "Week 1 Exercises", banner and page title the same, heading "Worksheet 2.2 Week 1 Exercises", `index.html` present. |
| Generated image with no `xml:id` | The piece uses the full document's file (`ws-week1-5-2.svg`), so assets are shared. |
| Same tests on an article | Numbers kept. See the title and figure-number gaps below. |

Not checked: loading a package in a real LMS, how the HTML looks in a browser, the
banner-hiding theme, documents with parts, WeBWorK or other server-generated
exercises, and the pinned core (it has the `serial-stamp` pass, but the spike ran
only against the checkout).

## Gaps the spike found

- **PDF block numbers can drift.** *Fixed in Phase 1* by setting LaTeX's counters;
  see "LaTeX numbering" above. When the spike ran, a second worksheet's figure was
  "Figure 2.2" in HTML but "Figure 2.1" in its PDF.
- **An article prints its title twice in PDF.** *Fixed in Phase 1*: the title block
  is switched off.
- **Every SCORM package is about 10 MB.** *Fixed in Phase 2*: about 2 MB, by
  leaving out source maps and compressed duplicates.
- **Every package carries every generated asset** of the whole document, because the
  build copies the generated folder whole. *Still open*; see "Phase 2 as built".
- **Every package has the same manifest identifier.** *Fixed in Phase 2.*
- **Navigation is still on the page.** *Fixed in Phase 2.*
- **Footnote numbers** in a PDF restart, where they would otherwise continue from
  earlier in the document.
- **Only single-target references are handled.** *Fixed 2026-11-29*: a list or a
  range that leaves the piece shows its usual text, unlinked.
- **A target's own custom stylesheet.** *Fixed in Phase 1*: the division stylesheet
  imports it.
- **The approach leans on core internals**: the `$serial-stamp` variable, the
  `pi:` stamps, and the override of `$root`. Core documents the override, but a
  rename upstream would break this silently. The Phase 1 tests guard against
  that, and should be run whenever `CORE_COMMIT` moves.

## Configuration

All of this is built; see "One attribute: `divisions`" for the rules.

```xml
<!-- one SCORM package per homework, and a zip of them all -->
<target name="homework" format="html" compression="scorm"
        divisions="hw-01 hw-02 hw-03" output-filename="homework.zip"/>

<!-- every worksheet that has an xml:id -->
<target name="worksheets" format="html" compression="scorm" divisions="worksheet"/>

<!-- one division: still a set, of one, at output/week1/ws-week-one.zip -->
<target name="week1" format="html" compression="scorm" divisions="ws-week-one"/>
```

In Python, as PreTeXt.Plus would use it:

```python
target = project.new_target(
    "homework", "html", compression="scorm",
    divisions="worksheet", output_filename="homework.zip",
)
target.build()
```

## Phases

1. **One piece, PDF.** *Drafted 2026-11-23; on hold since 2026-11-29.*
2. **One piece, SCORM.** *Done 2026-11-23.* See "Phase 2 as built".
3. **Collections.** *Done 2026-11-23.* See "Phase 3 as built".
4. **PDF number fidelity.** *Drafted in Phase 1; on hold with it.*
5. **Getting SCORM right.** *In progress.* The open items in the section of that
   name, with testers trying real packages in their LMS.
6. **PreTeXt.Plus.** Expose a target with `divisions` in the build service.
7. **Documentation.** Guide section.
8. **Collections of slideshows.** See "Slideshows are a later goal".
9. **PDF, taken up again**, once numbering is settled.
   Also for another time: a quick, standalone-like way to build one division. See
   "Standalone targets are a different thing, and stay".
10. **Later, upstream.** Move the pruning into core's assembly as a real pass, with
    the shell ancestors, standalone numbering, and literal LaTeX numbers handled
    there. The CLI stylesheets then shrink to nothing.

## Open questions

- Should a piece carry only the generated assets it uses? It needs a way to know
  them that does not depend on scanning the page.
- Should ordinary SCORM and zip targets get the same size trimming? It is safe for
  them too, but changes what an existing target produces.
- Should a long division, a chapter say, keep a table of contents for its own
  sections?
- File names: `xml:id` for now. Would a name made from the title be better for
  an LMS upload dialog?
- Should a build write an index (CSV or JSON) listing each division's
  `xml:id`, title and file, for bulk upload or for PreTeXtHub?
- Should a division with no `xml:id` be buildable, under a name the CLI makes up?
- Should a collection generate assets only for its divisions? One pass over the
  whole document is simple, but wasteful for three exams out of a large book.
- Should outward references link to a deployed copy of the full book when the
  publication file gives a base URL?
- What may be a piece? `chapter`, `section`, `subsection`, `subsubsection`,
  `worksheet`, `handout`, `exercises` and `reading-questions` are allowed
  (`utils.STANDALONE_DIVISIONS`). Parts, appendices and other back matter, and
  blocks such as a single `exercise` or `project`, are refused. A division
  *inside* an appendix is allowed, and is right in HTML but wrong in the PDF draft.
- Can a selection be narrowed? A kind selects across the whole document, so in the
  `course` template `divisions="worksheet"` takes the in-class activities along
  with the homework. There is no "worksheets of this chapter" and no exclusion.
- Does the existing `-x` option keep its present meaning? With `divisions` it is
  ignored with a warning. It could instead build just that one of the selected
  divisions, which would be handy while writing.

## What changed from the July plan

| July 2026 | Now | Why |
|---|---|---|
| Extract the division, wrap it in an empty `article` or `book`, build that as a new document | Prune the assembled tree inside the conversion, keeping the real root and ancestors | Numbers are stamped during assembly from position, so a new document always restarts at 1. Keeping numbers is now the default. |
| Stage a copy of the source and a derived publication file | Build from the original source file | No second assembly, so the old plan's main risk is gone, and assets are shared. |
| Standalone numbering; `chapter-start` for chapters | Numbers from the full document | Decision 3. |
| Outward references become the target's title | Outward references show their normal text, unlinked | The full tree is available at render time. |
| Empty wrapper title, except SCORM and zip | Division title is the document title | Decision 4. The article PDF case still needs the title suppressed. |
| Strict containment: only divisions that fit directly in an `article` or `book` | Any division, since its ancestors stay | Follows from keeping the ancestors. |
| Three entry points: `-x`, a division file as target, manifest attributes | Manifest target attribute first | PreTeXt.Plus cannot use command-line flags. |
