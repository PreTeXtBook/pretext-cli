"""Reading core's validation report: which messages it holds, and how severe.

Core writes one consolidated report (see `core.validate`). A message from the
"validation-plus" stylesheet states its own severity; a message from the
RelaxNG schema does not. `pretext validate --fail-on` needs a severity for
every message, so this module supplies one.
"""

import typing as t
from pathlib import Path

# Least to most severe, so a position in this tuple is a rank.
SEVERITIES = ("advice", "warning", "error")

# How the validation-plus stylesheet announces each severity.
PLUS_PREFIXES = {
    "PTX:ADVICE: ": "advice",
    "PTX:WARNING: ": "warning",
    "PTX:ERROR: ": "error",
}

# The check core names for every message of the RelaxNG schema, and for its
# survey of experimental constructs (which are not problems at all).
SCHEMA_CHECK = "schema"
EXPERIMENTAL_CHECK = "experimental"


class ValidationResult(t.NamedTuple):
    """What `Target.validate_source` learned from core's report."""

    # The number of messages of each severity in `SEVERITIES`.
    counts: t.Dict[str, int]
    # Locations using an experimental construct; never a failure.
    experimental: int
    report: Path

    @property
    def message_count(self) -> int:
        """Every problem in the report, whatever its severity."""
        return sum(self.counts.values())

    def failures(self, fail_on: str) -> int:
        """The number of messages at least as severe as `fail_on`."""
        threshold = SEVERITIES.index(fail_on)
        return sum(
            count
            for severity, count in self.counts.items()
            if SEVERITIES.index(severity) >= threshold
        )


def report_messages(lines: t.List[str], report_form: str) -> t.List[t.Tuple[str, str]]:
    """The messages of a report, each as its check and its first line of text.

    That first line begins with one of `PLUS_PREFIXES` when the message came
    from the validation-plus stylesheet.
    """
    messages: t.List[t.Tuple[str, str]] = []
    if report_form == "terse":
        # One message per line, and nothing else in the file: five
        # tab-separated fields, of which the fourth is the check and the fifth
        # the text. A message core could not locate is passed through whole, so
        # a line without those fields is still a message, with no check known.
        for line in lines:
            if not line.strip():
                continue
            fields = line.split("\t")
            if len(fields) > 4:
                messages.append((fields[3], fields[4]))
            else:
                messages.append(("", line))
        return messages
    # A full report opens with a preamble that describes a message's fields
    # (including "check:"), so reading starts at the first section banner to
    # avoid mistaking that description for a message. From there a message is a
    # run of lines that opens with its text and closes with its check.
    banner = "=" * 70
    first_section = lines.index(banner) if banner in lines else 0
    prefix = "    check: "
    headline = ""
    for line in lines[first_section:]:
        if not line.strip() or line == banner:
            headline = ""
        elif line.startswith(prefix):
            messages.append((line[len(prefix) :].strip(), headline))
            headline = ""
        elif not headline:
            headline = line
    return messages


def message_severity(check: str, text: str) -> str:
    """The severity, one of `SEVERITIES`, of one message of a report.

    `check` is core's name for the check that raised the message: `SCHEMA_CHECK`
    for a RelaxNG message, a kebab-case id such as "image-description-missing"
    for a validation-plus message, or "" when core could not locate the message
    and passed it through whole. `text` is the message's first line, which
    begins with one of `PLUS_PREFIXES` when the stylesheet stated a severity.

    Never called for `EXPERIMENTAL_CHECK`: those are counted apart.
    """
    for prefix, severity in PLUS_PREFIXES.items():
        if text.startswith(prefix):
            return severity
    # The schema states no severity, and a violation of it is an error. So is
    # anything else that states none, or states one unknown here: validation
    # fails closed, so that a run never passes on a message it did not
    # understand.
    return "error"


def count_messages(
    lines: t.List[str], report_form: str, report: Path
) -> ValidationResult:
    """Tally a report's messages by severity, experimental constructs apart."""
    counts = {severity: 0 for severity in SEVERITIES}
    experimental = 0
    for check, text in report_messages(lines, report_form):
        if check == EXPERIMENTAL_CHECK:
            experimental += 1
        else:
            counts[message_severity(check, text)] += 1
    return ValidationResult(counts, experimental, report)
