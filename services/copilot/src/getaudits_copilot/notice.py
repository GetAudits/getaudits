"""The AI notice an administrator accepts before AI is turned on (feature 010 T2; FR-010-01).

It names the provider and the processing region, says what is sent and that results are drafts,
and on data handling quotes only what the AWS documentation states (research R4, spec Q9). A new
wording gets a new version; an administrator accepts the version shown to them.
"""

from getaudits_shared.ai import NOTICE_VERSION

VERSION = NOTICE_VERSION


def notice_text(region: str) -> list[str]:
    """The notice as paragraphs, for the AI settings page; `region` is the AWS region code."""
    return [
        "AI features use Amazon Bedrock, with models by Anthropic (Claude).",
        f"Requests are processed in the AWS region {region}.",
        "What is sent: the words a person types, a file they choose to convert, and figures"
        " that person may already see in GetAudits. People's names are replaced with labels"
        " such as Auditor 1; emails, phone numbers, signatures and audit photos are never sent.",
        "AWS states: \"Amazon Bedrock doesn't share your content with model providers under"
        ' any mode." and "AWS may retain your inputs and outputs for abuse detection. The'
        " model provider doesn't receive them.\"",
        "Everything AI writes is a draft for a person to check. AI does not decide anything,"
        " and nothing it writes is a statement of compliance or certification.",
        "You can turn AI off at any time; nothing already saved changes.",
    ]
