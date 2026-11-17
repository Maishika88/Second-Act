"""The "About your information" note shown before the intake starts.

It says, in plain words, where the information comes from, where her answers
go, and what she should not type. It has two versions, because the honest
answer depends on whether AI replies are switched on (an API key is set up):

- AI off: nothing she types leaves her browser tab.
- AI on:  her intake answers and chat messages are sent to Anthropic's Claude API.

Facts about Anthropic come from its own documentation, checked Nov 14, 2026:
- API and data retention: https://platform.claude.com/docs/en/manage-claude/api-and-data-retention
- Data residency: https://platform.claude.com/docs/en/manage-claude/data-residency
If those pages change, update this note (and the README section "Data residency").
"""

SHORT = "Your answers stay in this browser tab. Please don't type your full name, address, phone number, SIN or document numbers."

SOURCES = (
    "- **Where the information comes from:** public web pages from the Government of Ontario "
    "and the Government of Canada. Every fact shows its source and date."
)
TAB_ONLY = (
    "- **What Second Act keeps:** your answers stay only in this browser tab. "
    "They are not saved to a file or database, and closing the tab deletes them."
)
AI_OFF = (
    "- **AI replies:** not switched on yet, so nothing you type leaves this tab. "
    "When they are, what you type will be sent to Anthropic's Claude API to write the reply. "
    "This note will say so, and explain where that data goes."
)
AI_ON = (
    "- **AI replies:** to write a reply, your intake answers and messages are sent to "
    "Anthropic's Claude API. Anthropic stores API data in the United States, and the reply "
    "may be processed outside Canada. By default Anthropic does not keep this conversation, "
    "except where the law requires it, or for up to 2 years if its safety systems flag it. "
    "Sources: [API and data retention](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention), "
    "[Data residency](https://platform.claude.com/docs/en/manage-claude/data-residency)."
)
DONT_TYPE = (
    "- **Please don't type:** your last name, address, phone number, email, Social Insurance "
    "Number (SIN), or immigration or document numbers. A first name and your city are all "
    "Second Act needs."
)


def data_note(ai_on: bool) -> str:
    """The full note, as Markdown bullets."""
    return "\n".join([SOURCES, TAB_ONLY, AI_ON if ai_on else AI_OFF, DONT_TYPE])
