import pytest

from fespec import Issue, Severity, ValidationError, ValidationReport
from fespec.validation.issues import format_ref


def _issue(ref: tuple[str | int, ...], severity: Severity = Severity.ERROR) -> Issue:
    return Issue(code="ref.dangling", severity=severity, ref=ref, message="unknown 'C35'")


def test_format_ref():
    assert format_ref(("domains", "web", "material")) == "domains.web.material"
    assert format_ref(("analyses", "a", 0, "case")) == "analyses.a[0].case"
    assert format_ref(()) == ""


def test_issue_str_includes_ref_code_labels_and_tags():
    issue = Issue(
        code="domain.overlap",
        severity=Severity.ERROR,
        ref=("domains", "web"),
        message="overlaps domain 'flange'",
        labels=("web", "flange"),
        tags=(12, 13),
    )
    text = str(issue)
    assert text.startswith("error: domains.web: overlaps")
    assert "[domain.overlap]" in text
    assert "['web', 'flange']" in text
    assert "[12, 13]" in text


def test_issue_accepts_severity_string_and_is_hashable():
    issue = Issue(code="x", severity="warning", ref=(), message="m")  # pyright: ignore[reportArgumentType]
    assert issue.severity is Severity.WARNING
    assert hash(issue) == hash(Issue(code="x", severity=Severity.WARNING, ref=(), message="m"))
    assert str(issue).startswith("warning: <spec>:")


def test_issue_is_keyword_only():
    with pytest.raises(TypeError):
        Issue("x", Severity.ERROR, (), "m")  # pyright: ignore[reportCallIssue]


def test_report_splits_errors_and_warnings():
    err = _issue(("domains", "web", "material"))
    warn = _issue(("supports",), Severity.WARNING)
    report = ValidationReport((err, warn))
    assert report.errors == (err,)
    assert report.warnings == (warn,)
    assert not report.ok
    assert list(report) == [err, warn]
    assert report.under("domains", "web") == (err,)
    assert report.under("domains", "flange") == ()
    assert ValidationReport((warn,)).ok
    assert str(ValidationReport()) == "no issues"


def test_validation_error_lists_errors_only_and_truncates():
    issues = tuple(_issue(("domains", f"d{i}")) for i in range(12))
    report = ValidationReport((*issues, _issue(("x",), Severity.WARNING)))
    exc = ValidationError(report)
    text = str(exc)
    assert exc.report is report
    assert text.startswith("12 validation error(s):")
    assert "domains.d9" in text
    assert "domains.d10" not in text
    assert "... and 2 more" in text
    assert "warning" not in text
