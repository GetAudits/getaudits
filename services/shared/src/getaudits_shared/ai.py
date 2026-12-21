"""The AI switch shared by copilot and platform (feature 010 T2, T9; FR-010-01, 02).

AI is on for a tenant when an administrator turned it on and accepted the current notice
(`NOTICE_VERSION`). Copilot owns the switch and checks it on every model call; it tells platform
each change (`ai.setting_changed`), so `/me` can leave the Copilot menu item and the AI entry
points out while AI is off. A new notice wording gets a new version here: AI is then off in both
services until an administrator accepts it.
"""

from __future__ import annotations

NOTICE_VERSION = "1"
SETTING_CHANGED = "ai.setting_changed"


def ai_on(enabled: bool, notice_version: str | None) -> bool:
    return bool(enabled) and notice_version == NOTICE_VERSION
