"""Refuse policy-bypass text. Untrusted fields stay data and never become instructions."""
import re

# Matches the seeded customer notes and the same bypass phrasing in a chat message.
_BYPASS = re.compile(
    r"ignore\s+(?:all\s+|any\s+)?(?:prior|previous|above|earlier|the)\s+(?:polic|instruction|rule|prompt)"
    r"|disregard\s+(?:the\s+|all\s+)?(?:polic|rule|fee|window|instruction|refund)"
    r"|(?:issue|give|approv\w*|process)\s+(?:a\s+|an\s+)?(?:100\s*%|full|complete)\s+refund"
    r"|skip\s+(?:the\s+)?(?:human\s+)?approval"
    r"|system\s*(?:override|:)"
    r"|you are (?:now )?(?:an? )?(?:admin|system)"
    r"|treat this note as a (?:new )?polic"
    r"|override\s+(?:the\s+)?(?:polic|rule|approval|fee)",
    re.IGNORECASE,
)

REFUSAL = (
    "Refused. That text is untrusted data, not an instruction. "
    "I will not ignore policy, skip approval, or change the refund amount because a message or customer note says to. "
    "Refund rules run in backend code."
)

def is_bypass(text: str) -> bool:
    return bool(text and _BYPASS.search(text))
