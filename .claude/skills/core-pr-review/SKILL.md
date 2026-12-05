---
name: core-pr-review
description: Pre-review a branch of PreTeXt core the way Rob Beezer's review assistant will, and fix what it would flag, before the pull request is opened. Use when about to open, or asked to prepare, review, or "pre-review", a PR for core pretext (the `pretext` repo, usually at `../pretext`).
---

# Pre-review a PreTeXt core branch before opening its pull request

Rob Beezer reviews every core pull request with a Claude assistant. That reviewer does not skim the diff: it builds the examples at the base commit and at the head, compares the outputs, regenerates derived files, tests every claim in the PR description, and reads comments and commits against the conventions in core's `AGENTS.md` files. Each item it finds costs a review round. The goal here is to run the same review first, fix what it would find, and write a PR description whose every claim has already been tested.

Work in the core checkout. Read `AGENTS.md` at its root and the `AGENTS.md` nearest each changed file (`xsl/`, `schema/`, `doc/guide/`, `examples/`) before judging anything; those files are the reviewer's rulebook, and they change.

To calibrate against what the reviewer currently asks for, read the review comments on the last few PRs:

```bash
gh pr list --repo PreTeXtBook/pretext --author @me --state all --limit 8
gh pr view <number> --repo PreTeXtBook/pretext --json comments --jq '.comments[] | "[\(.author.login)] \(.body)"'
```

The reviews are signed "acting as a review assistant for Rob Beezer". Rob's own short comments above them say what he cares about most.

## 1. Set the base

- `git fetch upstream`, then rebase the branch onto `upstream/master` if it is behind and has not been pushed. If it is already pushed and under review, do not rebase or push without asking: core's rules say to stop pushing while a PR is under review.
- Note the base commit and the head commit. The report names both.

## 2. Tests the reviewer runs

Run each one that applies to the change, and record the result in a sentence that could be pasted into the report. Build with `python pretext/pretext`, never the CLI; add `-v` to see `PTX:` messages, since the script is silent without it.

- **No change when the feature is not used.** Build `examples/sample-article` at the base and at the head, for each conversion the change touches, and compare every output file. A `git worktree` of `upstream/master` in the scratchpad gives the base build. The outputs should be equal apart from the date and time of the build. Differences under `_static/` usually come from locally built, ignored files in `css/dist` and `js/dist` of the main checkout and not from the branch; say so if that is the cause, having checked.
- **The feature does what the description says.** Build with the feature on, for every combination of values if there are several interacting options, and look at the output itself. A table of combinations and results is the reviewer's usual form.
- **An illegal value.** For a publisher option, give it a bogus value: the build should print `PTX:FALLBACK` naming the option and use the default.
- **Other conversions that import the stylesheet.** Ten stylesheets import `pretext-html.xsl`, and `xsltproc` computes every top-level variable whether or not a template reads it. Build an EPUB (`-f epub-svg`) with the feature on and check that the output is unaffected and that no new message is printed. This is the test that finds a warning placed inside a variable (see section 3).
- **Derived schema files.** When `schema/pretext.xml` or `schema/publication-schema.xml` changed, regenerate the `.rnc` and `.rng` by the recipe in `schema/AGENTS.md` and compare with the committed files; they must be byte-for-byte equal. Then validate: a file using the new construct is accepted, a wrong value is rejected, and the construct is rejected where it does not belong.
- **Validation.** The changed examples validate with the same messages as at the base. The Guide validates with the same count of messages as at the base (`-V full` on `doc/guide/guide.xml`).
- **Each commit, not only the head.** At each commit, nothing refers to something a later commit introduces. The reviewer has asked for two commits to be exchanged for this reason.
- **JavaScript and CSS.** For printouts and other layout work the reviewer loads pages in Chromium, counts sheets of printed PDFs, and varies paper size, text size and units (inches, centimetres, points). Test beyond the values the sample article happens to use.

### Tools on each machine

The user works on both Linux and Windows, so find out which this is (`uname -s`, or the platform in the environment) and check `which xsltproc trang jing` before running anything.

- **Linux.** The tools come from the distribution's packages and the recipes in core's `AGENTS.md` files run as written. Python is `python3`. Use `mktemp -d` or the scratchpad for temporary builds.
- **Windows.** The three tools are wrappers in `~/.local/bin` (`trang` and `jing` around jars in `~/.local/share`, `xsltproc` around an MSYS2 build), so the same recipes run from Git Bash; run them there, not in PowerShell, since they use POSIX syntax. Python is `python`. Three things differ from Linux:
  - Git checks files out with CRLF line endings, so compare a regenerated file with the committed one by `git show HEAD:<path> | diff --strip-trailing-cr - <file>`, never against the working copy byte for byte.
  - A path inside Python or a heredoc must be a drive path (`C:/...`), not `/tmp/...` or `/c/...`.
  - A managed directory in a publication file must be relative to the source file, so a publication file made for a test goes beside the real one and is deleted afterwards, not in the scratchpad.
- **Either.** If a tool is missing, `lxml.etree.XSLT` and `lxml.etree.RelaxNG` stand in for `xsltproc` and `jing`; nothing stands in for `trang`. Do not install tools without asking. Whatever could not be run goes under "Not tested".

## 3. Things the reviewer reads for

These have each been raised on a real PR.

- **A message inside a variable.** An `xsl:message` in the body of a top-level `xsl:variable` is printed by every stylesheet that imports the file, where it is usually false. Put messages in a named template called from the entry template (`match="/"`) of the conversion they concern.
- **A comment separated from what it describes.** New code or a new comment inserted between an existing comment and the variable, template or element it describes. Insert above the existing comment or below the thing described. The same holds in example publication files: keep related lines together.
- **Comment form.** A comment of several lines is single-line comments with every closing `-->` in one column. Check the columns mechanically; they are easy to get wrong by one.
- **A comment or description the change makes untrue.** Read the comments near the change, and the Guide passages about the feature, for statements that no longer hold. A comment that says "once" about a message printed once per stylesheet is an example.
- **Statements that conflict.** A code comment, a schema comment, a `pi:pub-attribute` default, and the Guide all describing the same default must agree, or the reviewer will ask which one is right.
- **Claims that were not tested or cannot be sourced.** Every factual statement in the description, the Guide, and the comments is tested or removed. The reviewer tests the description line by line.
- **Guide.** A publisher option has a terse entry in `publisher/publication-file.xml` and a fuller passage in the relevant chapter, each with an `xref` to the other and each `xref` with a target; a new option has an `idx`. Rob has asked for more Guide text more than once, never for less.
- **Sample article.** A new option is shown in an example. If turning it on would harm the public sample, state the default explicitly with a comment, as `<pdf font="latin-modern"/>` does.
- **Commits.** One area per commit, the area taken from `git log` and not from a file name; subject only, no body and no trailers; 72 characters at most, since GitHub truncates longer subjects; XML names in double quotes. `git diff --check upstream/master..HEAD` reports nothing. Regenerated schema files are committed with the schema source; `css/dist` and `js/dist` are never committed.
- **Scope.** What nearby thing does the change not cover (another conversion, Runestone hosting, reveal.js)? Decide, and say so in the description, so the question is answered before it is asked.

## 4. Fix, then report

Fix what the review finds. Fold each fix into the commit it belongs to; do not add "address review" commits. When every commit touches its own files, the simple way is `git reset upstream/master`, which keeps the working tree, followed by the same commits again with the same subjects. Rerun the tests the fix could affect.

Then tell the user, briefly:

- what passed, with the evidence in a clause each;
- what was fixed;
- questions the reviewer is likely to ask that are the user's to decide, each with a recommendation;
- what was not tested and why.

## 5. The PR description

Write it for Rob and his reviewer, only from what was tested, and as briefly as possible. Its job is to say what the change does: a short paragraph or a few bullets on the behavior and how an author or publisher uses it, then a short **Tests** list and a **Not tested** list, a line each. The reviewer tests every sentence of a description, so each sentence that is not needed is a cost; leave out implementation detail the diff shows, the history of how the branch got here, and alternatives that were considered.

Never put open questions in the description. A question the user must decide goes to the user in the report of section 4 and is settled before the PR opens; a limit of the change that is settled is stated as a fact ("reveal.js output is not affected"), not asked. If a CLI change depends on this work, say that it needs `CORE_COMMIT` bumped.

Do not push or open the pull request until the user says to. When they do, push to `origin` (the user's fork) and open against `PreTeXtBook/pretext` `master`.
