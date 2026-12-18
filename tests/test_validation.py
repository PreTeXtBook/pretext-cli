from pathlib import Path

import pytest

from pretext import validation

BANNER = "=" * 70


def test_report_messages_reads_a_terse_report() -> None:
    """A terse report is one message per line; a line core could not split into
    fields is still a message, with no check known."""
    lines = [
        "main.ptx\t/pretext[1]/article[1]\t12\tschema\tnot allowed here",
        "main.ptx\t/pretext[1]/article[1]/image[1]\t20\timage-description-missing"
        "\tPTX:WARNING: You have an image without any description",
        "",
        "PTX:ADVICE: a message with no location",
    ]
    assert validation.report_messages(lines, "terse") == [
        ("schema", "not allowed here"),
        (
            "image-description-missing",
            "PTX:WARNING: You have an image without any description",
        ),
        ("", "PTX:ADVICE: a message with no location"),
    ]


def test_report_messages_reads_a_full_report() -> None:
    """A full report describes its fields in a preamble, which is not a
    message, and prefaces a section with prose, which is not one either. A
    message pairs its check with the line that opens it."""
    lines = [
        "Validation Report",
        "    check:  a short name for the check (described in the preamble)",
        BANNER,
        'Messages: RELAX-NG schema validation, from "jing"',
        BANNER,
        "",
        'element "p" not allowed here',
        "    file: main.ptx",
        "    line: 12",
        "    check: schema",
        "",
        BANNER,
        "Messages: experimental constructs in use",
        BANNER,
        "",
        "A paragraph of explanation that no check follows.",
        "",
        'element "notation" not allowed here',
        "    check: experimental",
        "",
        "PTX:ADVICE: a long short description",
        "    file: main.ptx",
        "    check: image-shortdescription-length",
        "",
    ]
    assert validation.report_messages(lines, "full") == [
        ("schema", 'element "p" not allowed here'),
        ("experimental", 'element "notation" not allowed here'),
        ("image-shortdescription-length", "PTX:ADVICE: a long short description"),
    ]


@pytest.mark.parametrize(
    "fail_on, failures",
    [("advice", 6), ("warning", 3), ("error", 1)],
)
def test_failures_counts_at_and_above_the_threshold(
    fail_on: str, failures: int
) -> None:
    result = validation.ValidationResult(
        {"error": 1, "warning": 2, "advice": 3}, 4, Path("report.txt")
    )
    assert result.message_count == 6
    assert result.failures(fail_on) == failures


@pytest.mark.parametrize(
    "check, text, severity",
    [
        # The schema states no severity; a violation of it is an error.
        ("schema", 'element "p" not allowed here', "error"),
        # The validation-plus stylesheet states its own.
        ("image-source-with-scheme", "PTX:ERROR: The @source of an <image>", "error"),
        ("image-description-missing", "PTX:WARNING: You have an image", "warning"),
        ("unicode-en-dash", "PTX:ADVICE: An en dash", "advice"),
        # Validation fails closed: a message core could not locate and that
        # states no severity, or one stating a severity unknown here, is an
        # error, so a run never passes on what it did not understand.
        ("", "a message with no location and no severity", "error"),
        ("some-future-check", "PTX:NOTICE: a severity added to core", "error"),
        # A stated severity holds even when the message could not be located.
        ("", "PTX:ADVICE: a message with no location", "advice"),
    ],
)
def test_message_severity(check: str, text: str, severity: str) -> None:
    assert validation.message_severity(check, text) == severity


def test_count_messages_sets_experimental_constructs_apart() -> None:
    lines = [
        "main.ptx\t/pretext[1]\t3\tschema\tnot allowed here",
        "main.ptx\t/pretext[1]\t4\texperimental\tnew markup",
        "main.ptx\t/pretext[1]\t5\tunicode-en-dash\tPTX:ADVICE: An en dash",
    ]
    result = validation.count_messages(lines, "terse", Path("report.txt"))
    assert result.counts == {"error": 1, "warning": 0, "advice": 1}
    assert result.experimental == 1
