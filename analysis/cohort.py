"""Prior exposure and message-level refinements for the replay cohort."""

import re

PILOT = frozenset(
    """
07b57159 09d9abe9 0ca72c0c 11ef2190 17c2cf98 2965219c
4130c9a7 4222016d 479c5e9f 47d9fc04 6a7964ed 7563bddf 89cf9e13 92833a43
a20a4070 ba1b4916 c99032e9 d4c4d47d da6566ff f93127ef
""".split()
)
PARTIAL = "c84c0ad3"
IDE = re.compile(r"^<(ide_selection|ide_opened_file)>.*?</\1>\s*", re.S)
AUTOMATED = (
    "<task-notification",
    "<teammate-message",
    "<system-reminder",
    "<bash-input",
    "<bash-stdout",
    "<bash-stderr",
    "<tool-use-error",
    "<local-command",
    "<command-",
    "[Request interrupted",
)


def flags(sid):
    return {"piloted": int(sid[:8] in PILOT), "partially_read": int(sid[:8] == PARTIAL)}


def never(sid):
    return not any(flags(sid).values())


def exclusion(event, text):
    """Apply only to deliveries that passed the original label rules."""
    origin = event.get("origin")
    if event.get("promptSource") == "system" or (
        isinstance(origin, dict)
        and origin.get("kind")
        in {"task-notification", "system", "hook", "teammate", "agent"}
    ):
        return "automatic_origin"
    text = text.strip()
    while IDE.match(text):
        text = IDE.sub("", text, count=1).strip()
    if text.startswith(AUTOMATED):
        return "automatic_wrapper"
    blocks = event["message"]["content"]
    attachment = isinstance(blocks, list) and any(
        b.get("type") in ("image", "document") for b in blocks
    )
    return None if text or attachment else "no_instruction"
