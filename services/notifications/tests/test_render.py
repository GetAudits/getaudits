"""Template rendering (006 T23; FR-006-32; BR-006-06): escaped values, no header injection."""

from getaudits_notifications.templates import (
    DEFAULTS,
    PLACEHOLDERS,
    SAMPLE,
    render,
    unknown_placeholders,
)


def test_values_fill_the_placeholders_in_text_and_html():
    out = render("Audit {{report_no}}", "At {{ location }} on {{audit_date}}", SAMPLE)
    assert out.subject == "Audit AUD-000001"
    assert out.text == "At Sample site on 2027-01-06"
    assert "At Sample site on 2027-01-06" in out.html


def test_html_escapes_values_and_template_text():
    """BR-006-06: a name can never add markup to the email."""
    values = {"location": '<script>alert("x")</script> & Co'}
    out = render("S", "<b>Site</b>: {{location}}", values)
    assert "<script>" not in out.html
    assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; &amp; Co" in out.html
    assert "&lt;b&gt;Site&lt;/b&gt;" in out.html
    # The plain-text part keeps the value as written.
    assert out.text == '<b>Site</b>: <script>alert("x")</script> & Co'


def test_subject_never_carries_a_line_break():
    out = render("Report {{location}}", "B", {"location": "A\r\nBcc: someone@example.com"})
    assert "\n" not in out.subject and "\r" not in out.subject
    assert out.subject == "Report A Bcc: someone@example.com"


def test_only_https_report_links_become_links():
    good = render("S", "{{report_link}}", {"report_link": "https://example.invalid/r?a=1&b=2"})
    assert '<a href="https://example.invalid/r?a=1&amp;b=2">' in good.html
    bad = render("S", "{{report_link}}", {"report_link": "javascript:alert(1)"})
    assert "<a " not in bad.html


def test_missing_values_are_empty():
    assert render("{{rating}}", "{{score}}!", {}).text == "!"


def test_unknown_placeholders_are_listed_once():
    assert unknown_placeholders("{{location}} {{nope}}", "{{ nope }} {{also bad}}") == [
        "nope",
        "also bad",
    ]
    assert unknown_placeholders(*(f"{{{{{k}}}}}" for k in PLACEHOLDERS)) == []


def test_defaults_use_known_placeholders_and_claim_nothing():
    assert [d.key for d in DEFAULTS] == ["completion", "critical"]
    for d in DEFAULTS:
        assert unknown_placeholders(d.subject, d.body) == []
        text = (d.subject + d.body).lower()
        for claim in ("complian", "certif", "accredit"):
            assert claim not in text
