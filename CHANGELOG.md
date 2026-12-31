# Change Log

All notable changes to the PreTeXt-CLI will be documented in this file (admittedly started rather late in the game).

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Instructions: Add a subsection under `[Unreleased]` for additions, fixes, changes, and removals of features accompanying each PR.  When a release is made, the github action will automatically add the next version number above the unreleased changes with the date of release.

## [Unreleased]

## [2.61.0] - 2026-12-31

Includes updates to core through commit: [accfd21](https://github.com/PreTeXtBook/pretext/commit/accfd212eb544b0e72c71da57c10b110f86f68ef)

### Added

- `pretext build --latest-runestone` builds HTML and slideshows with the latest release of Runestone Services, downloaded if necessary.  In Python, use `Target.build(latest_runestone=True)`.
- A `figure` can hold a `stack` of two or more images, which share the caption and number of the figure.
- Validation accepts named styles and palettes in PreFigure diagrams, and `define-style`, `define-palette`, and `palette` in a `prefigure-preamble`.
- HTML printouts: the text size in the print preview can be 22 or 24 points.

### Changed

- HTML and slideshow builds use the release of Runestone Services bundled with the CLI, instead of downloading the latest one.  A new release of Runestone Services can no longer break the builds of an existing version of the CLI; its fixes arrive with the next version of the CLI, or with `--latest-runestone`.
- `pretext support` reports the bundled version of Runestone Services.
- Images from `latex-image` are cropped with version 2 of pdfCropMargins, and PyPDF2, which is no longer maintained, is no longer installed.
- Slideshows color programs with Runestone's code highlighter, as HTML output does, in place of Prism.  The highlighter loads from Runestone's CDN, unless the publication file asks for local resources; then the build places Runestone Services, as an HTML build does.
- HTML: a `program` or `pf` is colored with Runestone's code highlighter in place of Prism, so it matches the editor of interactive programs, in light and dark modes, and uses the monospace font of the theme.  Programs in `basic` and `llvm` are no longer colored.  Custom CSS or JavaScript that relies on Prism's class names, such as `token` or `language-python`, needs to be updated.
- HTML printouts: the print preview can end a page inside a long block, such as an `example` or a `solution`, to avoid a large gap at the foot of the page.
- PreFigure diagrams are built with version 0.8.2 of PreFigure, which draws odd roots of negative numbers and leaves a gap where a curve has no real value.

### Fixed

- `pretext deploy` now reports the correct GitHub Pages URL when the remote ends in `.git/`.
- `pretext validate` no longer reports results from a previous run when core cannot produce a new validation report.
- `pretext deploy` no longer puts a GitHub access token in the messages and links it prints, or in its request to GitHub for the repository's name.  This happened when the token was stored in the URL of the git remote, as it is when `pretext deploy` sets up the remote.
- `pretext deploy` sets up the remote correctly when the pasted URL of the repository ends with a slash.  If an earlier attempt left an incorrect remote, run `git remote remove origin` and deploy again.
- Generating datafiles, program traces, YouTube thumbnails, and previews of interactives no longer fails when other generated files, such as QR codes, are missing.
- A server for WeBWorK, STACK, or Asymptote that does not respond no longer leaves a build waiting forever.
- A division holding only worksheets and handouts can also have an `author`, `objectives`, or `outcomes`.
- HTML: the title of a page, as shown in a browser tab, no longer contains stray markup or loses punctuation that follows mathematics.
- HTML: the Enter and Escape keys no longer cause a JavaScript error.
- HTML printouts: a knowl inside a knowl is open on a printout, and opened knowls have no background panel.
- LaTeX/PDF: a `figure` with a `stack` of subfigures compiles in a document that has no `sidebyside`.
- Journal LaTeX (experimental conversion): footnotes have their numbers in styles that set them as ordinals.
- PDF via XSL-FO: many missing pieces now appear, including the heading and bookmark of a `part`, the author of a division, the keywords and support of an article, the items of the front `colophon`, STACK plots, and three-dimensional `sageplot` images.
- Braille: the code of a `program`, the terms of a `glossary`, and the titles of list items are no longer missing.
- PDF via XSL-FO and braille: every line of a `console` input has its prompt or continuation prompt.



## [2.60.0] - 2026-12-25

Includes updates to core through commit: [ae3261d](https://github.com/PreTeXtBook/pretext/commit/ae3261ddf84be77707e103c88b207e9c308867b1)


### Fixed

- The `article`, `course`, `demo`, and `slideshow` templates of `pretext new` are valid again.  They had fallen behind the schema: front matter without a `titlepage`, image descriptions as bare text, a `listing` with a `caption`, a `program` with a `title`, chapters with no content, and images with no description.
- EPUB: many accessibility improvements.  Images carry their alternative text; the package holds accessibility metadata; notes, contents, and landmarks have the roles and names that reading systems expect; headings are ranked consistently; wide listings and tables can be reached by keyboard; and inline code wraps at the end of a line.
- HTML and EPUB: each page declares the language of its content, and so does a passage with its own `@xml:lang`, even for a language that PreTeXt has no localization for.
- HTML: a Mermaid diagram gets a proper text alternative.
- PDF via XSL-FO: the preview image of a `video`, `audio`, or `interactive` has alternate text, and a decorative image is marked as decorative.
- Braille: equation numbers are at the left of a numbered display, and local tags and cross-references to equations use the correct symbols.
- LaTeX/PDF: an `idx` inside a `task` now appears in the index.
- An `idx` or `notation` (or several in a row) with a space on both sides no longer leaves an extra space in the text, and leading whitespace in an index entry no longer affects its letter group.
- Generating `latex-image`, `asymptote`, `sageplot`, `mermaid`, and `prefigure` images no longer fails when other generated files, such as QR codes, are missing.

### Added

- `pretext validate --fail-on` (`error`, `warning`, or `advice`) names the least severe message that makes validation fail.  A schema violation is an error; the validation-plus stylesheet states the severity of each of its own messages.
- `docinfo/accessibility` declares the hazards of the content (`@hazards`), a `summary` of its accessibility, and, for an `epub`, a claim of conformance to WCAG.  The EPUB conversion records them in the package.
- `pretext validate` reports an `image` whose `@source` is a URL, since a remote image is never fetched.
- `julia` is recognized as a programming language, with syntax highlighting in HTML.

### Changed

- WeBWorK representation files now live in `webwork/representations/` inside the generated directory, following core.  They are regenerated automatically at the next build.  Old files are not removed: the `.xml` files directly in `webwork/` are no longer used and can be deleted.
- The names of generated WeBWorK problem (`.pg`) files now begin with the kind of exercise (`inline-1_1.pg`, `exercises-1_1.pg`), so that two problems with the same number no longer overwrite each other.  If you copied these files to a WeBWorK server, upload them again.
- The `jsxgraph` element, deprecated since 2018, is now ignored, and its graph does not appear in any output.  Use an `interactive` with `platform="jsxgraph"` instead; a deprecation message gives the steps.
- The publication file's `source/@webwork-problems`, deprecated since 2022, is now ignored.  WeBWorK files are always in the generated directory.
- JSXGraph interactives use version 1.14.4 of JSXGraph.
- PreFigure diagrams are built with version 0.8 of PreFigure.
- Preview images for YouTube videos are downloaded at a higher resolution.  Regenerate the `youtube` assets to replace existing ones.
- `pretext validate` now fails (exit code 1) on errors and warnings only.  Advice, such as a note that an image's `shortdescription` is longer than some screen readers will read, is still in the report but no longer fails validation; use `--fail-on advice` for the earlier behavior.


## [2.59.0] - 2026-12-09

Includes updates to core through commit: [c293839](https://github.com/PreTeXtBook/pretext/commit/c2938399f13a00be407bec54a04848afcc93af57)

### Added

- `html/@visibility` in the publication file chooses how search engines treat the HTML output: `public` invites them to index every page and follow its links, and `unlisted` asks them not to.  Without the attribute, pages carry no instruction for search engines.  `pretext deploy` puts the same instruction on the landing site it generates: unlisted if any deployed target is unlisted, otherwise public if any is public.  A custom site (`site/site.ptx`) can choose for itself with `<ptx-visibility>public</ptx-visibility>` or `<ptx-visibility>unlisted</ptx-visibility>`.
- `html/resources/@css-host` (`local` or `cdn`) chooses where the theme's CSS comes from, apart from the JavaScript.  `<resources host="cdn" css-host="local"/>` builds a customizable theme into the output while the JavaScript comes from the CDN.  Without it, the CSS follows `resources/@host`.
- An `xref` can point to a `datafile`, and its text is the file's name (in HTML, a knowl holds the file).  A `listing` can hold a `datafile` of text, which HTML displays.  Validation warns of an `xref` to a `datafile` that is hidden.

### Fixed

- HTML: in dark mode, the light background meant for images is no longer put on every inline SVG, such as MathJax output and Mermaid diagrams, only on images.
- HTML: inline code in a cross-reference takes the color of the link.
- HTML printouts: the titles of `paragraphs` are styled as such at any depth of the printout, and the headings of exercises and tasks are no longer styled as titles of `paragraphs`.
- The publication file schema now accepts the options core supports, including LaTeX `fonts`, STACK, and the Mermaid `layout-engine`, so valid publication files no longer fail validation.
- Journal LaTeX (experimental conversion): theorem-like blocks restart their numbers where blocks are numbered, and figures and tables share those numbers, as in other formats.

### Changed

- When the publication file names a `journal` that enforces its own numbering (so far, The Electronic Journal of Combinatorics), the journal's numbering replaces the publication file's `numbering` in every output format, so numbers and cross-references agree with the journal's pages.
- Runestone: a book hosted on a Runestone server gets course and reader settings from the server, rather than from values written into each page.

## [2.58.0] - 2026-12-05

Includes updates to core through commit: [c2790c4](https://github.com/PreTeXtBook/pretext/commit/c2790c434049dee495fcd7e6fb0a96d6dbe6bf90)

### Added

- Experimental: a target can build divisions of its source as web pages or SCORM packages of their own.  Add `divisions="..."` to an `html` target, listing the divisions to build, separated by spaces.  A word that is a kind of division (`chapter`, `section`, `subsection`, `subsubsection`, `worksheet`, `handout`, `exercises`, or `reading-questions`) selects every division of that kind that has an `xml:id`; any other word is the `xml:id` of one division.  Each division becomes a single page holding only that division, with no table of contents, search, or previous/next buttons.  It is numbered afresh, as if it were the whole document, and a cross-reference to something outside it shows its usual text without a link.  The target makes one output per division, named for its `xml:id`, even when only one is selected.  
  - With `compression="scorm"` each is `<xml:id>.zip`, a SCORM package titled with the division's title, with a manifest identifier of its own, and about a fifth the size of an ordinary SCORM build since source maps and other unused files are left out.  
  - Without `compression` each is a directory, and `pretext view` opens a page listing them.  
  - If the target has an `output-filename`, which must end in `.zip`, the outputs are also gathered into one zip file of that name.  For example, `<target name="assignments" format="html" compression="scorm" divisions="worksheet" output-filename="assignments.zip"/>` makes one SCORM package per worksheet and a zip of them all, and `divisions="hw-01 hw-02"` makes two.


### Fixed

- HTML printouts: page breaks no longer depend on the width of the browser window, the print preview shrinks to fit a narrow window, the layout for phones no longer changes headings and lists on a printout, and an element that is not displayed no longer takes up room on a printout.

## [2.57.0] - 2026-11-25

Includes updates to core through commit: [34afc80](https://github.com/PreTeXtBook/pretext/commit/34afc8027a3bc3f5efd64dba86ac1265556dc4d0)

### Added

- WeBWorK problems are now cached individually, like `latex-image`, `asymptote`, `sageplot`, and `prefigure` assets.  Each problem's representations file and images are kept in `.cache/webwork/<hash>/`, so when some problems change (or another target with the same source is built), only the changed problems are sent to the WeBWorK server.  A change to the project's PG macro files (including `docinfo/latex-image-preamble`) or to the server's version regenerates every problem.  A problem hosted on the server, or the course's macros there, can change without the CLI noticing; run `pretext generate webwork -f` after such a change.  `pretext prune-cache` removes stale problems too.
- A worksheet or handout `page` accepts a `pages` attribute.  A whole number, such as `pages="2"`, lays the page out on that many sheets in the print preview, breaking between tasks and stretching workspace to fill each sheet; `pages="multiple"` uses as many sheets as the content needs.  LaTeX output is unchanged.

### Fixed

- `pretext generate webwork` (or `myopenmath`) on a project without those assets generated no longer generates them twice.
- `pretext deploy` prints links using the repository's current name on GitHub, so they stay correct after the repository is renamed or transferred.
- `pretext deploy` no longer prints the remote URL when it reports connecting to GitHub, so a personal access token saved in that URL is not shown.
- HTML printouts: a block taller than a printed page is split between pages, and its continuation is styled as such, instead of running off the page.
- Runestone: a Parsons problem's `depends` may separate names with any whitespace, including line breaks, and a `block` without a `name` can no longer satisfy a dependency.


## [2.56.2] - 2026-11-07

Includes updates to core through commit: [d6a846c](https://github.com/PreTeXtBook/pretext/commit/d6a846cc46399b6e2484eda40c2930bb3c80c5ce)

### Fixed

- Runestone HTML builds no longer fail while reading the Runestone Services file, which now begins with a declaration of its encoding.
- LaTeX: a boxed `fillin` has closed sides, a `fillin` in a table cell keeps its full height, and partial table rules keep their width when the `calc` package is loaded.
- EPUB: code blocks and table borders take the color of the text, so they stay readable in dark mode, and images get a white background as in HTML.
- HTML: an image `datafile` has alt text, taken from its `description` when there is one.
- HTML: a GeoGebra interactive calls a `listeners` function only when an attached script defines one.
- HTML: standalone pages without a table of contents no longer raise a JavaScript error.
- WeBWorK: a server that refuses its credentials is reported with a message instead of a traceback, and a warning notes that a non-default `@password` becomes public once the book is published.
- YouTube thumbnails are downloaded over HTTPS.

### Changed

- A `console` may give its `input` and `output` in any order, so a session can start with output.

## [2.56.1] - 2026-10-24

Includes updates to core through commit: [da19341](https://github.com/PreTeXtBook/pretext/commit/da193419f0746242287b2358094a496029ca9671)

### Fixed

- An interrupted build no longer leaves a partially copied file in the generated-asset cache, which later builds would have reused. Cached assets and the asset table are now written to a temporary file and renamed into place.
- A target's `output-filename` is now honored for `latex` targets, and for `pdf` and `beamer` targets built with `--latex` or `latex-source="yes"`. These builds had named the file after the source instead.
- A `beamer` target now honors `latex-source="yes"`, as a `pdf` target does.

## [2.56.0] - 2026-10-20

Includes updates to core through commit: [da19341](https://github.com/PreTeXtBook/pretext/commit/da193419f0746242287b2358094a496029ca9671)

### Added

- A CSL `biblio` accepts nine more fields: `container-title-short`, `collection-number`, `event`, `version`, `number-of-volumes`, `chapter-number`, `archive`, `archive_location`, and `status`. Citation styles use them, and default formatting shows them too.
- Runestone builds include a template where Runestone places `eBookConfig` overrides.

### Fixed

- Image descriptions in HTML and EPUB span 80% of the available width instead of being squeezed by a narrow image. In the enlarged-image dialog, the description stays with the image and the close button is always visible.
- Appendages of an open problem, such as a discussion, are headed with their numbers in HTML, and XSL-FO prints the appendages of an open problem's `task`.
- XSL-FO: wide `tabular` columns keep room for their longest word, formulas in cells are measured by their rendered width, and a `creator` or `origins` no longer stops a heading from running in. The first paragraph of a list item and the first line of a footnote are not indented, and a display inside an indented paragraph is centered.
- LaTeX: the cross-reference font applies to every number in a cross-reference's text.
- References formatted with a CSL style no longer break when a `biblio` field cannot be converted.

### Changed

- Hybrid cross-references to a `task` or list item shorten the number of its container, and include a part number only when the reference crosses parts. Within its `exercise`, a reference to a `task` reads like "(b.ii)", and a reference by serial number alone reads like "(a)".
- A list item inside an `exercise` no longer takes a number from the `exercise`, and global-phrase text for an item of a named `list` always names the list.
- The `salem` HTML theme defaults `html/@design-width` to 725. EPUB, reveal.js, and Jupyter output always use a design width of 600, whatever the HTML theme.
- Runestone builds warn when a chapter or subchapter has no `@label`, since its ID would then be constructed.

## [2.55.0] - 2026-10-01

Includes updates to core through commit: [ee0a7e1](https://github.com/PreTeXtBook/pretext/commit/ee0a7e135e3346f0b0c6192822d6942424cb4af0)

### Added

- HTML printouts have font choices and font resizing in the printing options dialog, for accessibility.
- Formatted references are now a generated asset like any other, built when needed and regenerated when the bibliography, the citations, or the chosen style changes. `pretext generate references` is no longer a debugging-only step.
- A `citations` optional dependency (also part of `all`) installs `citeproc-py-styles`, which supplies the Citation Style Language (CSL) styles that journals use: `pip install pretext[citations]`.

### Changed

- Template publication files use the new `html/knowl/@exercise-reading` name (formerly `@exercise-readingquestion`), and their comments now list current defaults and values, including `read-aloud`, GeoGebra `play-button`, `slide-numbering`, and Beamer options.
- Naming a supported `journal` in the publication file now selects that journal's CSL style, so PreTeXt formats references and citations in every output format instead of BibTeX. These styles need `citeproc-py-styles` (see above); without it, references fall back to default formatting. Choose a different style with `common/citation-stylesheet-language/@style`.


### Fixed

- The course template's `denver` theme now sets its main color with `color-main`; the `primary-color` it used before is ignored by that theme.
- HTML printouts paginate better: no page opens with blank writing space or a lone footnote, page breaks look past hidden solutions, changing the paper size takes effect when solutions are shown or hidden, and Safari no longer prints blank pages.
- Google Fonts whose family names contain spaces now load.
- Fill-in-the-blank exercises read the dynamic substitutions file only when something will be substituted.
- Missing or mismatched generated references now leave citations as authored, rather than breaking the build.
- Journal LaTeX: the required files for the probability and statistics journal (a zip archive) are unpacked, and the Springer Nature link is updated.

### Changed

- Template publication files use the new `html/knowl/@exercise-reading` name (formerly `@exercise-readingquestion`), and their comments now list current defaults and values, including `read-aloud`, GeoGebra `play-button`, `slide-numbering`, and Beamer options.
- Naming a supported `journal` in the publication file now selects that journal's Citation Style Language (CSL) style, so PreTeXt formats the references instead of BibTeX. Choose a different style with `common/citation-stylesheet-language/@style`, now in the publication schema.

## [2.54.0] - 2026-09-26

Includes updates to core through commit: [20d1054](https://github.com/PreTeXtBook/pretext/commit/20d10545401ca7b4fa820d59b78de6e88f8dce6b)

### Added

- `pretext prune-cache` command to remove stale cached assets from the cache directory.
- Old timestamped run logs in a project's `logs` folder are now removed automatically, keeping only recent ones.
- Slides in reveal.js and Beamer slideshows can show PreTeXt numbers, controlled by the new `@slide-numbering` publisher attribute. Blocks in a `slideshow` are now numbered without restarting in each `section`.
- Runestone `cardsort` cards can include `feedback` (experimental).
- The HTML output detects when MathJax fails to load and reports it (including to Runestone).

### Fixed

- LaTeX counters for distinct figure, project, exercise, and open problem numbering now have hyphen-free names, and a subfigure's full number comes from its figure's counter.
- PreFigure tactile builds no longer delete the SVG output or leave a stray SVG 1.1 copy behind.
- In slideshows, punctuation after inline mathematics is kept when the mathematics is embedded.
- XSL-FO output turns a keyboard apostrophe into a typographic apostrophe.
- EPUB: plain title and subtitle in the package metadata and default cover image, correct math declarations in the manifest, and a warning when LaTeX fails to make the default cover image.

### Changed

- Each type of `exercise` now has a single name, used consistently in `rename`, `list-of`, and the publication file (for example, `html/knowl/@exercise-reading` replaces `@exercise-readingquestion`). Old names are deprecated and upgraded automatically.
- German localization updated.

## [2.53.0] - 2026-09-17

Includes updates to core through commit: [7b18258](https://github.com/PreTeXtBook/pretext/commit/7b1825851e008cb7fc56f2099da354728f7e9edd)

### Added

- `pdf` targets accept a `method` attribute selecting the route to the PDF: `latex` (the default) or `fo`, the LaTeX-free route through XSL-FO and Apache FOP.
- `lualatex` is now a usable `latex-engine`, with a matching entry in `executables.ptx`.
- `latex-engine` is now permitted by the schema on every target, not just `pdf` ones; it has always been the engine that compiles `latex-image` assets for all formats.
- A `stack` of subfigures can now live inside a `figure`.
- `origins` element for xrefs for mathematical blocks.

### Fixed

- XSL-FO PDF builds now generate their images as SVG, and generate `latex-image` assets at all. Previously they inherited the LaTeX route's asset settings and produced a PDF with every generated image missing.
- XSL-FO PDF builds now install the MathJax node packages they need to render mathematics and its speech alternate text.
- A target's `xsl` setting is reported as unsupported on the XSL-FO route rather than being silently ignored.
- `--all-formats` no longer mutates the shared asset-format table, which leaked into later targets of the same format in the same run.
- Images below a sidebyside panel (such as in an exercise in a sidebyside) now get their specified width.
- Improvements for support/thanks for articles.

### Changed

- `pdf-method` is deprecated in favor of `method` together with `latex-engine`, which separate the route to the PDF from the engine that compiles it. Existing manifests keep working and warn.

## [2.52.3] - 2026-09-04

Includes updates to core through commit: [2c8806b](https://github.com/PreTeXtBook/pretext/commit/2c8806b9988f855e94d185fb145226bf6c0a5b20)

### Fixed

- fix error with entities when building (with newest lxml).

## [2.52.2] - 2026-09-01

Includes updates to core through commit: [4578f97](https://github.com/PreTeXtBook/pretext/commit/4578f97859d2e08b76b32ca1c487af7716bd0d64)

### Fixed

- latex-images copy correctly for resources host="cdn" builds.

## [2.52.1] - 2026-09-01

Includes updates to core through commit: [f3edd6a](https://github.com/PreTeXtBook/pretext/commit/f3edd6ab606d81e0f93914ad3ec33ec40acc89a6)

## [2.52.0] - 2026-08-31

Includes updates to core through commit: [a08c973](https://github.com/PreTeXtBook/pretext/commit/a08c973ef798252a395b7bad55de5429c62a6fb7)

### Added

- Geogebra play button capability.

### Fixed

- Image zooming button now hidden in printouts.

## [2.51.0] - 2026-08-28

Includes updates to core through commit: [da96691](https://github.com/PreTeXtBook/pretext/commit/da96691159216f7aacab5cc88429ee60233b65b0)

### Fixed

- Better error detection and reporting in case `pretext deploy` is unsuccessful.
- Improved image zooming in HTML output
- Footnotes in printouts display correctly in HTML
- Long lists in printouts now break across pages correctly.


## [2.50.0] - 2026-08-24

Includes updates to core through commit: [5db49ad](https://github.com/PreTeXtBook/pretext/commit/5db49adcff964748dba917941936989e6ca9f09f)

### Fixed

- Improve custom `ol` markers in HTML output, especially for safari browsers.
- Doenet loading improvements
- Workspace and solutions for printouts work better (in the right order).
- Asymptote rendering recognizes the version of asymptote installed (and reacts accordingly).

### Changed

- `pretext validate` now follows core, which checks the source against both schemas in one pass and adds a survey of the experimental constructs in use to the report. An experimental construct is not an error, so it no longer makes validation exit non-zero; it is counted and reported separately, since its markup may change without a deprecation cycle.
- `pretext validate --method` now selects only where the checks run: `local` (an installed jing, the default) or `server` (jing as a remote service). The shape of the report has moved to `pretext validate --report-form`: `full` (the default) or `terse` (machine-readable, one tab-separated message per line), so `--method terse` becomes `--report-form terse`.

### Removed

- `pretext import` command (LaTeX conversion via plastex) completely removed.  It was an experimental feature that never reached a stable enough state to be useful.
- CodeChat support has been removed. Builds no longer write the `.mapping.json` source-to-output map, `codechat_config.yaml` is no longer a managed project resource (`pretext update-project` deletes an unmodified one), and the devcontainer template no longer forwards the CodeChat Server ports or installs the CodeChat extension. Neither Codespaces nor the PreTeXt Tools VS Code extension use it.
- `pretext validate --dev` (and `--method local-dev`), since validation now always consults the development schema and reports what only the production schema rejects as an experimental construct.
- Ordered-lists as a way to structure multi-part exercises has been deprecated (use `<task>` instead).

## [2.49.1] - 2026-08-13

Includes updates to core through commit: [5836dfc](https://github.com/PreTeXtBook/pretext/commit/5836dfcbdc342841acdbe266871a204c8a9dc8cc)

## [2.49.0] - 2026-08-13

Includes updates to core through commit: [ddf48d0](https://github.com/PreTeXtBook/pretext/commit/ddf48d0b0da1ac5eb315f53f3fac3ee56a127fe6)

### Changes

- Improve printout reflowing, especially on hide solution toggle.

## [2.48.1] - 2026-08-09

Includes updates to core through commit: [94cd93d](https://github.com/PreTeXtBook/pretext/commit/94cd93d9e175822173f5a4d89870b346aedd6717)

### Fixed

- Bug that prevented building a project that contained dynamic FITB questions.
- Consistent alignment of slide content.

## [2.48.0] - 2026-08-08

Includes updates to core through commit: [6f1b557](https://github.com/PreTeXtBook/pretext/commit/6f1b557cb7aed2b86eb40187c21b56009f97ea1b)

### Added

- Improvements to Fill-In-The-Blank questions.
- Headnote element.
- Support for gdscript activecode.

### Changed

- WeBWorK javascript is no longer versioned.


## [2.47.1] - 2026-08-04

Includes updates to core through commit: [35f8d01](https://github.com/PreTeXtBook/pretext/commit/35f8d01149b0f657cd6fbd8d67865e0f6d487560)

### Fixed

- Bug with distributed CSS themes

## [2.47.0] - 2026-08-04

Includes updates to core through commit: [d308285](https://github.com/PreTeXtBook/pretext/commit/d3082856ff572a27ccd6bfe4d3aae1a1e7dc6cc1)

### Added

- Built-in screen reading (read-aloud).
- Projects with workspace now get print-preview pages.
- Table notes (footnotes for tables).

### Fixed

- Bug where some math did not render in printouts.

## [2.46.0] - 2026-08-03

Includes updates to core through commit: [ea9c025](https://github.com/PreTeXtBook/pretext/commit/ea9c025222639b69dd7bf87dd3b9a48b507b8418)

### Added

- The `jing` executable can now be set in `executables.ptx`, so validation can use a jing that isn't on your search path (including a command with options, such as `java -jar /usr/share/java/jing.jar`).
- `pretext validate --method` chooses how to validate: `local` (an installed jing, the default), `local-dev` (the development schema, same as `--dev`), `server` (jing as a remote service, needing no local install), or `terse` (machine-readable, one tab-separated message per line).
- `pretext validate --engine salve` (EXPERIMENTAL) runs the RelaxNG check with the salve-annos validator from the pretext-tools VS Code extension instead of jing, needing no Java. It installs itself with npm on first use, and needs node. It finds the same problems as jing, but words them differently and does not repeat follow-on messages, so a report from it is not comparable to jing's line for line. Please try it and report differences.

### Changed

- `pretext validate` now produces core's consolidated validation report, written to `logs/`. Alongside the schema messages from jing it includes the "validation-plus" checks that no schema can express, and every message names the source file, path, line, and an excerpt of the offending text -- rather than line numbers of an assembled file you never see.
- Schema validation during a build or generate now warns with a count and writes the messages to `logs/schema-errors.log` (with the assembled source they refer to alongside), instead of putting them on the terminal. It is skipped when jing isn't installed, and never blocks a build.
- Validation now uses jing exclusively; lxml is no longer tried, since it cannot compile the PreTeXt schema (which incorporates PreFigure's).
- External directory specification should now go in the `<docinfo>` element rather than the publication file.
- The `liblouis`, `pdfsvg`, and `pdfpng` executables are no longer used (braille goes through the `louis` Python bindings, and PDF conversion through pyMuPDF). They are still accepted in `executables.ptx`, with a warning, so existing projects keep working.

### Fixed

- Legacy (v1) `project.ptx` manifests now supply the full set of executables to core, instead of omitting `mermaid`, `perl`, `fop`, and `jing`.

## [2.45.0] - 2026-07-26

Includes updates to core through commit: [eec7477](https://github.com/PreTeXtBook/pretext/commit/eec74773ac46acb74bb423b7b216d64b2416ee27)

### Fixed

- SCORM with assessment tracking now works with Blackboard.

### Added

- Improvements to the Braille output format.
- Improvements to the EPUB output format.
- Improvements to the Jupyter notebook output format.
- Upgrade to latest release of revealjs for slideshow targets.  Includes support of single-file, offline slideshows and other slideshow improvements.
- Improvements to Fill-In-The-Blank questions.
- Asymptote support for offscreen rendering of images.
- Hypothesis.is support via publication file setting.


## [2.44.0] - 2026-07-08

Includes updates to core through commit: [07c8b5c](https://github.com/PreTeXtBook/pretext/commit/07c8b5c9a9a55e95ec27073e88bd5c9c61b9c161)

### Added
- Experimental support for beamer format builds (from a `<slideshow>`).  Use `<target name="slides" format="beamer"/>` in the manifest to build a beamer PDF. 
- Publication variable to use cdn javascript/css for HTML output instead of local copies.

### Fixed
- Better heading levels for HTML output to improve accessibility.

## [2.43.2] - 2026-07-07

Includes updates to core through commit: [ad605bb](https://github.com/PreTeXtBook/pretext/commit/ad605bb27faf9f12c2bcb3b98ea953533f1aacb4)

### Fixed
- Webwork task heading level bug
- Multi-paragraph introductions and conclusions in exercises and related now have spacing.


## [2.43.1] - 2026-06-30

Includes updates to core through commit: [73e61ec](https://github.com/PreTeXtBook/pretext/commit/73e61ec2c3f91468a80a12ce249fa69a734e6d26)

### Fixed

- Bug preventing latex images to be created when `latex-engine` is not set.

## [2.43.0] - 2026-06-28

Includes updates to core through commit: [73e61ec](https://github.com/PreTeXtBook/pretext/commit/73e61ec2c3f91468a80a12ce249fa69a734e6d26)

### Added

- Reader options menu for HTML output, in place of light/dark toggle.
- Additional accessibility improvements.
- Support for testing experimental PDF-FO method for generating PDFs.  This is an experimental method that uses Apache FOP to generate PDFs from XSL-FO.  It is not yet fully supported, but can be enabled by setting `pdf-method="pdf-fo"` on a target in the manifest.

## [2.42.0] - 2026-06-18

Includes updates to core through commit: [afb99f7](https://github.com/PreTeXtBook/pretext/commit/afb99f78226d4631e3fe87f5a0d4d41ff753e26f)

### Added

- You can now specify the debug level *after* the command (e.g., `pretext -v debug build` can now also be entered as `pretext build -v debug`).
- Temporary directories created by core pretext will now be cleaned up at all debug levels.  To save them for debugging, use the `--save-tmp-dirs` flag, as in `pretext --save-tmp-dirs build`.
- Added a `pretext validate` command that checks a target's source against the RelaxNG schema and exits non-zero on failure (use `--dev` for the development schema). Tries `jing` first, then falls back to lxml's built-in validator.
- Accessibility improvements for menu and search box in HTML output. 

### Changes

- Numbering of project-like now follow the same numbering as other elements by default.  More control over numbering of these elements added as publication variable.

## [2.41.2] - 2026-06-07

Includes updates to core through commit: [fc8221d](https://github.com/PreTeXtBook/pretext/commit/fc8221d5b8e7027f686729102e169c482fbd1fe5)

### Fixed

- Fix bug with packaging core pretext resources that prevented most recent commit from running.

## [2.41.1] - 2026-06-07

Includes updates to core through commit: [fc8221d](https://github.com/PreTeXtBook/pretext/commit/fc8221d5b8e7027f686729102e169c482fbd1fe5)

### Added

- `perl` executable added as possible key in executables, which might help with local webwork generation.
- Better support for social-media cards for HTML output.

### Fixed

- Enable publisher page breaks for "subexercises" element.

## [2.41.0] - 2026-06-03

Includes updates to core through commit: [f96a117](https://github.com/PreTeXtBook/pretext/commit/f96a117fce6e23c5af6df4038cad6ce87aec3ef9)

### Added

- Doenet exercises now work with Scorm builds.

### Fixed

- Scorm grade recording and restoration actually works now.

## [2.40.2] - 2026-05-31

Includes updates to core through commit: [6a4a9fb](https://github.com/PreTeXtBook/pretext/commit/6a4a9fbe58e2eea2acc748dd1f17091bec3b81c7)

## [2.40.0] - 2026-05-29

Includes updates to core through commit: [6a4a9fb](https://github.com/PreTeXtBook/pretext/commit/6a4a9fbe58e2eea2acc748dd1f17091bec3b81c7)

### Added

- Preliminary support for tracking student success in an LMS using SCORM builds.
- Bare `md` elements (without `mrow`) can now have `@tag` attributes.
- Xi:include can now be used for publication files.

### Changed

- WeBWorK representations now use individual files for each problem.  Added checking for these files as they are needed in the build process.
- `pretext update` command replaced by `pretext update-project` for updating the project files.

### Fixed

- Improvements to HTML worksheet/handouts styling and printability.
- Improvements to knowls when lots of math is present on page.

## [2.39.0] - 2026-05-10

Includes updates to core through commit: [b169423](https://github.com/PreTeXtBook/pretext/commit/b16942370f7710784c73c28349c62d4f368b3825)

### Changed

- PreTeXt now uses MathJax 4 for rendering math in HTML output.

### Fixed

- Handouts and worksheets avoid a blank page at the end of a document in Chrome on Windows.
- Permalinks are no longer selected when copying blocks of text.
- "list-of" improvements (avoiding conflicts with prefigure names).

## [2.38.3] - 2026-04-21

Includes updates to core through commit: [f22ebc5](https://github.com/PreTeXtBook/pretext/commit/f22ebc5d4ac96835c69e141ce89bd313c33210a2)

### Added

- Better support for building latex from pretext: detects when latex needs to be rerun multiple times.

### Fixed

- Bug that failed to detect webwork problems authored as local pg files.
- epub fillinmath and sfrac rendering.

## [2.38.2] - 2026-04-07

Includes updates to core through commit: [22c2cd3](https://github.com/PreTeXtBook/pretext/commit/22c2cd36f996308ae16df2b77aa60ee9af5a8e69)

### Fixed

- Fix for fill-ins for Runestone builds
- Annotated prefigure diagrams in printouts now correctly hide instructions.

## [2.38.1] - 2026-04-04

Includes updates to core through commit: [80f77ab](https://github.com/PreTeXtBook/pretext/commit/80f77abc530ebb9338b3fdfc8b349fdc2a919d4b)

### Added

- Backlinks on solutions and hints to their corresponding tasks in the main text.

### Changed

- LaTeX special characters with MathJax using the textmacros extension.

## [2.38.0] - 2026-04-01

Includes updates to core through commit: [8fa4391](https://github.com/PreTeXtBook/pretext/commit/8fa439172314b489e4b1b835564c08379b5de7bd)

### Added

- Support for "paragraphs" element in printouts (worksheets and handouts).
- Optional LaTeX link highlighting via the `latex/@link-highlight` publisher option.
- New quotation mark styles for Canada and Germany locales.

### Fixed

- Failed individual asset generation (when core does not produce the expected output file) now raises an error and is no longer silently treated as a success. This prevents incorrectly caching incomplete asset generation results.
- Landing page links for print and single-file targets now generate correctly.
- JavaScript bug in printouts that miscalculated workspace with slow-loading images.

### Changed

- The default Asymptote generation method is now `local` (using the local `asy` binary) instead of `server`. This improves reliability since the server method has been subject to breakage whenever the Asymptote web interface is updated. Users who need the server method can still opt in via `asy-method="server"` in `project.ptx`.


## [2.37.1] - 2026-02-19

Includes updates to core through commit: [4e4ff13](https://github.com/PreTeXtBook/pretext/commit/4e4ff13706654ca5eb4ff9936bc2acddbd4aa648)

### Added

- Design-width publication variable for interactives for improved sizing.
- Improvements to sidebyside images in slideshows.

### Fixed

- Improvements to printouts: hide image descriptions and order tasks correctly.
- Bug that incorrectly clipped prefigure images for portable builds


## [2.36.0] - 2026-01-14

Includes updates to core through commit: [3b7177a](https://github.com/PreTeXtBook/pretext/commit/3b7177a830a26fbb7595a2edeaf09478ca71ac93)

### Added

- Support for headers and footers in worksheets and handouts.
- Improved punctuation for LaTeX "cases" environment.

## [2.35.0] - 2026-01-08

Includes updates to core through commit: [d95a31b](https://github.com/PreTeXtBook/pretext/commit/d95a31b8ed95f8152b8fe66ddf8754f62ad65e24)

### Added

- Publisher controlled page breaks for PDF output

### Changes

- Simplified course template

## [2.34.0] - 2026-01-02

Includes updates to core through commit: [a7a0894](https://github.com/PreTeXtBook/pretext/commit/a7a089448b50916f7d114d9459185b049f96ccc8)

### Added

- Better support for portable builds that use worksheets and handouts (they print now).
- Improved print controls: show/hide hints/answers/solutions in print view.
- Improved whitespace in program elements.
- Support shortdescription and description for interactive elements.


## [2.33.2] - 2025-12-13

Includes updates to core through commit: [1c97959](https://github.com/PreTeXtBook/pretext/commit/1c97959297d51749717f9b34ce5da131c960b92d)

### Changed

- Simplify course template.
- Update requirements for `lxml` to version 6 for compatibility with python 3.14 on Windows.

## [2.33.1] - 2025-12-11

Includes updates to core through commit: [1c97959](https://github.com/PreTeXtBook/pretext/commit/1c97959297d51749717f9b34ce5da131c960b92d)

### Changed

- Improved `course` template and updated readme's for main templates.

## [2.33.0] - 2025-12-06

Includes updates to core through commit: [1c97959](https://github.com/PreTeXtBook/pretext/commit/1c97959297d51749717f9b34ce5da131c960b92d)

### Added

- The `latex-source` attribute, set to anything except "no", on a target with format `pdf` will copy latex source files to output directory.
- Improvements to ePub output format (core).
- Experimental dual static/interactive exercises with Runestone support (core).
- Improvements to `intertext` in display math (core).

## [2.32.0] - 2025-11-23

Includes updates to core through commit: [ce20f15](https://github.com/PreTeXtBook/pretext/commit/ce20f15d525f2d1e7a3c3fb8da3bb5fa9d16d3ee)

### Added

- PDF targets built with `--latex` flag will include the latex source in the output directory.

## [2.31.0] - 2025-11-20

Includes updates to core through commit: [65231d1](https://github.com/PreTeXtBook/pretext/commit/65231d1891e6a60f9e9d4873520e5d3e849e59b3)

### Added

- Support for Kotlin programming language in activecode. (core)
- Improvements for Mermaid image generation. (core)
- Image descriptions now work on Asymptote images. (core)

### Changed

- Display math can be placed inside `<md>` (without `<mrow>`) instead of `<me>`.  Numbered equations now specified with an attribute. (core)

### Fixed

- Bug that sometimes prevented `pretext view` from working due to permissions on mac.
- Typos in template publication files.
- Default output filename for the slideshow template is now `index.html` so `pretext view` will open directly to the slideshow.
- Bug that sometimes prevented a journal article style file from being downloaded.

## [2.30.2] - 2025-11-11

Includes updates to core through commit: [ad3ef3f](https://github.com/PreTeXtBook/pretext/commit/ad3ef3fb102bf393b9fe33ecb242848e5ca6b0df)

### Changed

- Runestone builds no longer try to generate codechat mapping (if you want to use codechat previews, use a non-runestone html build).

## [2.30.1] - 2025-11-10

Includes updates to core through commit: [e406b5c](https://github.com/PreTeXtBook/pretext/commit/e406b5c742d50f7b75a78aa5eac75bb285ad35b1)

### Fixed

- Bug preventing OPL WeBWorK problems from loading inside Runestone.


## [2.30.0] - 2025-11-06

Includes updates to core through commit: [6e68559](https://github.com/PreTeXtBook/pretext/commit/6e685595d5967d5d25eae299aab96dde54d89445)

### Added

- New `--slow` option for `pretext generate` to increase the timeout for interactive preview generation.
- Publisher options for hiding subtitle and byline in html page banner.
- Solution-like elements persist for Runestone assignment page.
- `worksheet` added to stable schema; `handout` added to dev schema.

### Changed

- When an update is available, report this on every run of pretext.
- `md` elements with no `mrow` produce math equations (previously `me`).

### Fixed

- Styling for non-math, non-interactive fillins in html.
- MathJax svg display in dark mode.
- Table justification in html.


## [2.29.2] - 2025-09-10

Includes updates to core through commit: [016b805](https://github.com/PreTeXtBook/pretext/commit/016b805e8716fc8d4246027f3e999c566a57442c)

### Fixed

- Bug which prevented two projects to be previewed at the same time on Windows.
- Better styling for html worksheets and handouts.
- Better spacing around paragraphs inside other containers.

## [2.29.1] - 2025-08-30

Includes updates to core through commit: [f076608](https://github.com/PreTeXtBook/pretext/commit/f0766084307211c240d1b54921507c27624cfd35)

### Changed

- Now checking for full list of deprecations from core pretext by default.

### Fixed

- Bug preventing locally authored WeBWorK from activating in Runestone.

## [2.29.0] - 2025-08-26

Includes updates to core through commit: [38f9e6c](https://github.com/PreTeXtBook/pretext/commit/38f9e6c394e64463946ccad634359345c207093e)

### Added

- A description list (`dl`) can now be set to `@width="wide"` to give more room for the titles/terms.

### Changed

- You can override the default table of contents "focus" (expandable levels) for a theme with a publication variable.

### Fixed

- Include introductions and conclusions for tasks in Runestone.
- Variety of styling improvements.
- `dl` with `@width="narrow"` now respected in HTML.
- detached proofs now reference their theorem with a knowl and without duplication.
- Project-like duplication for ActiveCode and CodeLens now fixed for Runestoone.

## [2.28.2] - 2025-08-18

Includes updates to core through commit: [488b019](https://github.com/PreTeXtBook/pretext/commit/488b019c8f79306ecdaf8a8dee20d0717ce7a034)

### Fixed

- Project-like that are inside a worksheet were not getting solutions in the backmatter.
- Added an optional `cname` attribute on the `<project>` in the manifest to allow deploy to work with github pages using custom subdomains.

## [2.28.1] - 2025-08-18

Includes updates to core through commit: [5fd31db](https://github.com/PreTeXtBook/pretext/commit/5fd31dbe840afff119b45bffdaf0921bd7afb1ae)

### Fixed

- Bug causing poor math output inside a sidebyside/stack.

## [2.28.0] - 2025-08-16

Includes updates to core through commit: [bec45fb](https://github.com/PreTeXtBook/pretext/commit/bec45fb595aa6d758e50e7e9eb7185405ada9f0d)

### Added

- New "handout" division, similar to worksheets, but intended for pages you print without exercises.
- `@workspace` can go on most paragraph-level elements in worksheets and handouts.
- Experimental support for improve bibliographies using citeproc.  `pretext generate references` will generate the required xml file in generated assets.
- Experimental support for generating STACK static assets.  `pretext generate stack` will generate the required assets.

### Fixed

- Footnotes inside detached `proof` works better in print conversion.
- Improve autoscroll of table of contents for HTML.

## [2.27.0] - 2025-08-12

Includes updates to core through commit: [132ca23](https://github.com/PreTeXtBook/pretext/commit/132ca234495d16ffbb8ad75fc06375f991000db4)

### Changed

- Legacy themes for HTML will now be automatically replaced with their new equivalents.

### Added

- Codelense trace improvements.

### Fixed

- Bug preventing authored webwork problems in projects from being generated.
- Runestone profile menu now works in mobile view.

## [2.26.0] - 2025-08-11

Includes updates to core through commit: [8b25e5f](https://github.com/PreTeXtBook/pretext/commit/8b25e5f6b8c1b0c8e0a9b2488cdb83cddd6e6ffd)

### Changed

- HTML links no longer produce footnotes with url; LaTeX puts url in parentheses (core).

### Added

- WeBWorK problems can be authored in bare PG (core).

### Fixed

- Bug preventing braille building to work.
- Bug preventing workspace in HTML worksheets when no special worksheet formatting is requested (core).
- Variety of HTML theme improvements (core).


## [2.25.1] - 2025-08-01

Includes updates to core through commit: [f15f9b9](https://github.com/PreTeXtBook/pretext/commit/f15f9b9fee75331d64d0fff4d757c479ef85fcb7)

### Fixed

- Bug in which qrcodes don't generate for video/audio if no interactive or youtube elements exist.

### Changed

- qrcodes for pdf are now generated based on a hash of the elements they point to in addition to the baseurl for the publication file.

## [2.25.0] - 2025-07-26

Includes updates to core through commit: [45be2cf](https://github.com/PreTeXtBook/pretext/commit/45be2cfe85fd54a3e5c03743226919eb1a6b2085)

### Changed

- NEW BEHAVIOR: the `pretext build -g` command will not use cached versions of assets when regenerating.  You can still generate assets and use the cache with `pretext generate`.
- Improve default settings in codespace settings.

## [2.24.0] - 2025-07-21

Includes updates to core through commit: [32262dd](https://github.com/PreTeXtBook/pretext/commit/32262dda4922a4535bcfb10fe1c66b50c51337ac)

### Changed

- Template devcontainer will now use versioned docker image.
- The `pretext upgrade` command will include prefigure and pelican if they are already installed.

### Fixed

- Bug that sometimes stopped `pretext view` from working in a codespace.

## [2.23.1] - 2025-07-14

Includes updates to core through commit: [c750a05](https://github.com/PreTeXtBook/pretext/commit/c750a05a2c35cad67dd269682e1618e3c1eb63dc)

### Fixed

- Better error messages when node version is too low for FITB generation step.
- Github actions now install the correct version of node for FITB generation step.
- Worksheet printing bug cause by top page margin has been fixed.

### Changed

- Better messages when build/generate completes with errors.

## [2.23.0] - 2025-07-11

Includes updates to core through commit: [899648f](https://github.com/PreTeXtBook/pretext/commit/899648f16a2f78760b5d309c98c623d9c63f09e3)

### Added

- Print preview for worksheets now has option to highlight workspace and compare the rendered workspace to the authored height.
- WeBWorK exercises can be generated using a local copy of PG (with the proper setup).

### Changed

- Generating dynamic substitutions now uses node instead of playwright.  Node 22.10 or greater is required.

## [2.22.0] - 2025-07-05

Includes updates to core through commit: [e6f9288](https://github.com/PreTeXtBook/pretext/commit/e6f92889e1e4978f71d7417be410ca379d6e9eff)

### Changed

- Printing worksheets from HTML should work a lot better now.  The "Print preview" page now matches the printed output, and you can toggle between letter and a4.  Worksheets can be authored with or without `<page>` elements and still get good results.

### Fixed

- Publication file in templates had incorrect element for latex cover setting.

## [2.21.0] - 2025-06-27

Includes updates to core through commit: [2bcef90](https://github.com/PreTeXtBook/pretext/commit/2bcef902b5938d357cb72c34a0999fdf922f46d2)

### Changed

- Python version 3.10 or higher is now required (removed support for python 3.8 and 3.9).

### Fixed

- Bug that caused MyOpenMath problems to be downloaded on every build, regardless of whether they were needed.
- Bug which caused error in `pretext view` when the `running_servers` file contained a blank line.

## [2.20.0] - 2025-06-20

Includes updates to core through commit: [1ef97c0](https://github.com/PreTeXtBook/pretext/commit/1ef97c03fda832b25d60d78edfbc729ee3a75683)


### Changed

- Default devcontainer setup now uses a simplified, versioned `pretext-full` docker image.

### Fixed

- Fill-in-the-blank questions do not need dynamic-subs assets for HTML-format builds; now they will no longer be generated.
- Sometimes the `pretext view` command did not work in Codespaces.  Now inactive server instances are removed immediately which should fix this issue.

### Added

- Sometimes something goes wrong with the pretext resources in `~/.ptx`.  You can now run `pretext init --system` to reinstall these resources for the current version.  This will also try to run `npm install` for the css themes.


## [2.19.3] - 2025-06-14

Includes updates to core through commit: [1b65b63](https://github.com/PreTeXtBook/pretext/commit/1b65b63c3a83292c22b46cf1e12795c4dd519cc0)

## [2.19.2] - 2025-06-04

Includes updates to core through commit: [b31d10b](https://github.com/PreTeXtBook/pretext/commit/b31d10bd04eebc7387bb1d55b1e64a603533c3e0)

## [2.19.1] - 2025-05-24

Includes updates to core through commit: [6a4f8ff](https://github.com/PreTeXtBook/pretext/commit/6a4f8ff46a481e01f583f796f6ea7701906a3dc3)

## [2.19.0] - 2025-05-23

Includes updates to core through commit: [2a9f32a](https://github.com/PreTeXtBook/pretext/commit/2a9f32ab41c6329d09961f0b9cd5e05424e61155)

## Added

- You can now build standalone targets as PDF, HTML, or a SCORM archive using `pretext build html -i path/to/ptx/file`.  Output will be placed adjacent to source.
- You can now build standalone targets from within a project (in case you want to build arbitrary files without creating targets for them).  Just add a target with `standalone="yes"` in the manifest.

## [2.18.3] - 2025-05-19

Includes updates to core through commit: [638c52a](https://github.com/PreTeXtBook/pretext/commit/638c52a4f65df4371f9b7f907ff709bf4fe8b076)

## Changed

- Update course template.

## [2.18.2] - 2025-05-16

Includes updates to core through commit: [11011fb](https://github.com/PreTeXtBook/pretext/commit/11011fbbd7e35d3e66063bc421cc86386ff6d748)

## Changed

- Update devcontainer for codespaces with more custom settings and suggested extensions.

## [2.18.1] - 2025-05-13

Includes updates to core through commit: [9be1596](https://github.com/PreTeXtBook/pretext/commit/9be1596d6ecab588c8a7c1a5c437c7785b895f23)

## [2.18.0] - 2025-05-06

Includes updates to core through commit: [1024036](https://github.com/PreTeXtBook/pretext/commit/1024036febe76e48c5f2a997a021cec5c68c97f2)

### Added

- Support for more journals.
- HTML build can now create a SCORM archive for uploading to an LMS.
- Further improvements for portable html builds (fewer auxilary files created).
- New "boulder" theme for minimal single-page HTML builds.
- Optional embed button (for getting `<iframe>` code to put in an LMS).
- Improvements to `program` element.

## Changed

- Improvements to wide elements in CSS themes
- Deprecated "matches" in exercises in favor of "cardsort"
- `Listing`s now use `title`s instead of `caption`s

## [2.17.1] - 2025-04-10

Includes updates to core through commit: [7936f3f](https://github.com/PreTeXtBook/pretext/commit/7936f3fd1595439fe86adc44ea9a4f8045372801)

### Fixed

- Bug preventing some repositories from using `pretext deploy`.

## [2.17.0] - 2025-04-09

Includes updates to core through commit: [2c3fda7](https://github.com/PreTeXtBook/pretext/commit/2c3fda724738cabba04c28378f91a64a72a0e7c2)

### Changed

- The CLI now uses your assembled source in case you use "versions" for checking for some source errors and deciding whether assets must be regenerated.  For example, if you change an asset in a component that is not part of a version, it will not trigger rebuilding all assets.

### Fixed

- Fixed a bug with the denver theme that displayed some tasks with their headings not inline.

## [2.16.1] - 2025-04-08

Includes updates to core through commit: [7017d8f](https://github.com/PreTeXtBook/pretext/commit/7017d8fcc7005984ffc7fad81d0a37062a529a9d)

## [2.16.0] - 2025-04-07

Includes updates to core through commit: [7017d8f](https://github.com/PreTeXtBook/pretext/commit/7017d8fcc7005984ffc7fad81d0a37062a529a9d)

### Addded

- New option for `pretext deploy`.  If you pass `--no-push` then deploy will commit your output to the `gh-pages` branch but not push.  This can be useful for CI/CD workflows or in case deploy encounters an authentication error.

### Changed

- The default devcontainer no longer includes a full LaTeX install.  If you run into trouble generating latex-images or building pdfs, see the README.md file for assistance.
- The default devcontainer no longer includes sagemath.  If you want to build sageplot assets, see the README.md file for assistance.


## [2.15.2] - 2025-03-31

Includes updates to core through commit: [7017d8f](https://github.com/PreTeXtBook/pretext/commit/7017d8fcc7005984ffc7fad81d0a37062a529a9d)

### Fixed

- Bug preventing github actions from completing deploy (internal).


## [2.15.1] - 2025-03-24

Includes updates to core through commit: [7017d8f](https://github.com/PreTeXtBook/pretext/commit/7017d8fcc7005984ffc7fad81d0a37062a529a9d)

### Added

- Portable html builds now embed SVGs directly into the html (so you no longer need to upload them separately).
- Coloraide package added as a dependency (for building custom themes).

## [2.15.0] - 2025-03-15

Includes updates to core through commit: [bd0998c](https://github.com/PreTeXtBook/pretext/commit/bd0998c5663b25a9d2272ebc0e97bea80b66dc05)

### Added

- Portable html: setting `/publication/html/platform/@portable="yes"` will create html output that doesn't rely on local css or js.  Useful when chunking level is set to 0 to get a single html file to upload to an LMS.
- Improved support for journals in the latex conversion.

### Fixed

- Dynamic substitution xml file was not generated on html build correctly; it is now.
- Bug where permalinks sometimes fail to be added if there is a webwork problem on the page.
- Miscellaneous HTML theme improvements.

### Changed

- Improved success feedback message.

## [2.14.0] - 2025-02-26

Includes updates to core through commit: [8f8858c](https://github.com/PreTeXtBook/pretext/commit/8f8858c9deaeeb1057c365aeaca52652abb496bd)

### Changed

- We now package the latest runestone services with the CLI and use the packaged versions in case there is no internet access to download them directly.  This allows builds to go through even if offline.

## [2.13.5] - 2025-02-16

Includes updates to core through commit: [2f6bfae](https://github.com/PreTeXtBook/pretext/commit/2f6bfaedec237e0024772dd1a7486b5559ec53df)

### Fixed

- Improve robustness of `pretext view` command.

## [2.13.4] - 2025-02-15

Includes updates to core through commit: [2f6bfae](https://github.com/PreTeXtBook/pretext/commit/2f6bfaedec237e0024772dd1a7486b5559ec53df)

### Fixed

- Update psutil requirement to 7.0 for consistent server checking with `pretext view`.

## [2.13.3] - 2025-02-14

Includes updates to core through commit: [2f6bfae](https://github.com/PreTeXtBook/pretext/commit/2f6bfaedec237e0024772dd1a7486b5559ec53df)

### Changed

- Allow deployment even if there are un-committed changes to the project folder; issue warning.

### Fixed

- Addressed another bug causing errors on `pretext update`.

## [2.13.2] - 2025-02-11

Includes updates to core through commit: [2f6bfae](https://github.com/PreTeXtBook/pretext/commit/2f6bfaedec237e0024772dd1a7486b5559ec53df)

### Changed

- Added a temporary hack to avoid build failures when not connected to the internet.  This will be reverted in 2.14 in favor of a more robust solution.

## [2.13.1] - 2025-02-11

Includes updates to core through commit: [2f6bfae](https://github.com/PreTeXtBook/pretext/commit/2f6bfaedec237e0024772dd1a7486b5559ec53df)

### Fixed

- Resolved bug with `pretext update`.
- Better warning messages if unable to build css with node.


## [2.13.0] - 2025-02-05

Includes updates to core through commit: [2f6bfae](https://github.com/PreTeXtBook/pretext/commit/2f6bfaedec237e0024772dd1a7486b5559ec53df)

### Added

- Logging is now available when the CLI is used programmatically (as a library).  See [docs/api.md](docs/api.md).

### Changed

- Asset generation of asymptote, latex-image, and sageplot now utilize a *generated-cache* of images (stored in `.cache` in the root of a project, but customizable in `project.ptx`).  This should speed up building and generating assets.

## [2.12.0] - 2025-01-16

Includes updates to core through commit: [3ce0b18](https://github.com/PreTeXtBook/pretext/commit/3ce0b18284473f5adf52cea46374688299b6d643)

### Added

- `pretext update` command will update managed files and the `requirements.txt` file to match current installed version of PreTeXt.

### Changed

- Improved help when deploy fails.
- Managed files (`project.ptx`, `requirements.txt`, etc) are now managed by comparing to stock versions, not by a magic comment at top.
- Only manage git-related files (`.gitignore`, `.devcontainer.json`, `.github/workflows/pretext-cli.yml`) when project is tracked by git.
- Only updates managed files when `pretext update` is run, instead on every run.
- Only check for new pretext version once a day.

### Fixed

- Removed unneeded warnings about pretext projects existing or not when running `pretext upgrade` and `pretext new`.

## [2.11.4] - 2025-01-11

Includes updates to core through commit: [42236bf](https://github.com/PreTeXtBook/pretext/commit/42236bf454d9e3f98bc25f0bb5186029710f17f7)

### Fixed

- Bug with `pretext view`.

## [2.11.3] - 2025-01-06

Includes updates to core through commit: [42236bf](https://github.com/PreTeXtBook/pretext/commit/42236bf454d9e3f98bc25f0bb5186029710f17f7)

## [2.11.2] - 2024-12-28

Includes updates to core through commit: [3c662c9](https://github.com/PreTeXtBook/pretext/commit/3c662c9fc70c6fa49c031c44ffaebcfbf61ce2f1)

### Fixed

- Improved codespace view command (now respects already running servers).
- CSS fixes for logo and references from core.

## [2.11.1] - 2024-12-25

Includes updates to core through commit: [e4edfd0](https://github.com/PreTeXtBook/pretext/commit/e4edfd0fe052d9dd91404667a42ff1c0932d114b)

### Fixed

- `pretext view` bug where a process is terminated abnormally

## [2.11.0] - 2024-12-24

Includes updates to core through commit: [e4edfd0](https://github.com/PreTeXtBook/pretext/commit/e4edfd0fe052d9dd91404667a42ff1c0932d114b)

### Added

- New and improved css style options.  See PreTeXt documentation.
- `pretext upgrade` command will run `pip install --upgrade pretext` using the same python you are running pretext from, for smoother upgrades.

### Changed

- `pretext view` now reuses the current local server correctly, and starts different local servers for different projects.  This allows you to correctly view multiple projects at the same time.

## [2.10.1] - 2024-12-10

Includes updates to core through commit: [e532f63](https://github.com/PreTeXtBook/pretext/commit/e532f6357afb849df2b54d10aef504ac88e4b271)


## [2.10.0] - 2024-12-06

### Added

- Support for building stand-alone documents without adding the source to the manifest.
- Support for upcoming html themes, including `pretext build --theme` to refresh theme without rebuilding entire project.

## [2.9.2] - 2024-11-22

### Fixed

- prefigure graphics were not not being recognized.

## [2.9.1] - 2024-11-09

### Changed

- prefigure dependency is now an optional install.  To get it, install pretext with `pip install pretext[prefigure]`.

## [2.9.0] - 2024-11-07

### Added

- Support for generating prefigure graphics.
- Always checks whether there is a new version of the CLI available.

## [2.8.2] - 2024-11-05

### Fixed

- Further video id bug.

## [2.8.1] - 2024-10-31

### Fixed

- Bug: could not use custom XSL on windows without special permissions
- Bug: Runestone issue "Failed to evaluate the AVT of attribute 'data-video-divid'"

## [2.8.0] - 2024-10-18

### Added

- From core: publication option to control latex style file.
- From core: default programming language can be set in `<docinfo>`

### Changed

- From core: `<bibinfo>` container for bibliographic information previous held in `<titlepage>` and `<colophon>`.
- Improved publication file template.

## [2.7.1] - 2024-10-03

### Fixed

- Bug: temporary directories from core not deleted on builds.

## [2.7.0] - 2024-09-24

### Added

- Support for reveal.js slides via `format="revealjs"`.
- Support for custom xsl that imports core xsl via `../xsl/pretext-[type].xsl`

### Fixed

- Bug preventing the extraction of webwork sets.

### Updated

- Github action will test build on older versions listed in requirements.
- Bumped `lxml` to at least 5.3 and `psutils` to at least 6.0.

## [2.6.2] - 2024-08-21

### Updated

- Newest version of core pretext.

## [2.6.1] - 2024-08-10

### Fixed

- `pretext view` should now work even if a previous view process did not exit properly.

## [2.6.0] - 2024-07-18

### Changed

- Updated the process for generating latex-image to use pyMuPDF instead of pdf2svg

### Fixed

- Only generate myopenmath problems when actually needed.

## [2.5.2] - 2024-07-17

### Fixed

- Bug with html build for source with version controlled components with duplicate ids.

## [2.5.1] - 2024-07-16

### Fixed

- For compatibility with Runestone you must install pretext with pip install pretext[homepage] in order to get the landing page features.

## [2.5.0] - 2024-07-15

### Added

- Automatically build a landing page for a project when deploying multiple targets.
- New (optional) github action workflows for publishing/deploying sites.
- Static versions of problems for MyOpenMath can now be downloaded using the CLI.  Build/generate for print as usual to get these.
- Support of mermaid diagrams.

### Fixed

- Improved `pretext import` command to handle modular latex files better.
- Turned off image conversions for `pretext import`.
- Always stage to a clean stage directory for `pretext deploy`.
- Improved output messages for info and error messages.

### Incorporated improvements from 'core' PreTeXt

- Parsons problems can have partially ordered solutions.
- Fill In The Blank problems improvements
- Improved MyOpenMath support
- Support "circular" cases for proofs (TFAE, eg)

## [2.4.1] - 2024-05-18

### Fixed

- Improved `pretext view` for inside codespaces.

## [2.4.0] - 2024-05-02

### Added

- `pretext import` command.  Pass a path to a `.tex` file and it will use PlasTeX to do its best to convert the latex to pretext.

## [2.3.10] - 2024-04-10

## [2.3.9] - 2024-03-02

### Fixed

- Temporary hack fixes `pretext view` issues in codespaces.

### Changed

- `pretext view` now opens browser sooner when you are not using codespaces.

## [2.3.8] - 2024-02-25

### Added

- Added this CHANGELOG.md file to track future changes to the PreTeXt-CLI.

### Changed

- Generating webwork will now continue in most cases where a single exercise is invalid, still creating a representations file.
- Improve error message when webwork-representations file fails to build.
