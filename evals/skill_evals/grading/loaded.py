"""Grade whether the agent loaded another skill that the skill under test points to.

A skill reaches another skill by naming it, such as "ASK the user, USING `/ask-better` if available". The
`loaded_skill` grader (field `skill`) passes when the agent, or a sub-agent, called the harness's skill tool with
that skill's name or read its SKILL.md with the read tool (a read that did not fail). A shell command that prints
SKILL.md is not counted. The harness installs a stand-in for the named skill (`cases.stub_skill`), so the run
shows the load without the other skill's rules changing the result.

Which tool call loaded the skill is an exact fact, so a script decides it. The skill tool's name and the skills
folder come from the harness adapter (`agent.py`).
"""

import re
from typing import Any

from inspect_ai.model import ChatMessage, ChatMessageAssistant, ChatMessageTool

from skill_evals.agent import READ_TOOL, SKILL_TOOL
from skill_evals.grading.reads import skill_path


def names_skill(value: object, skill: str) -> bool:
    """Return whether a tool argument names the skill, alone or with a plugin prefix such as `plugin:skill`."""
    return isinstance(value, str) and bool(re.fullmatch(rf"/?(?:[\w.-]+:)*{re.escape(skill)}", value.strip()))


def loads_skill(function: str, arguments: dict[str, object], skill: str) -> bool:
    """Return whether one tool call loads the skill: the skill tool with its name, or a read of its SKILL.md."""
    if function == SKILL_TOOL:
        return names_skill(arguments.get("skill", arguments.get("command")), skill)
    if function == READ_TOOL:
        return skill_path(arguments.get("file_path"), skill) == "SKILL.md"
    return False


def loaded(messages: list[ChatMessage], skill: str) -> bool:
    """Return whether any assistant message, the agent's or a sub-agent's, loaded the skill."""
    failed = {m.tool_call_id for m in messages if isinstance(m, ChatMessageTool) and m.error}
    return any(
        loads_skill(call.function, call.arguments or {}, skill)
        for message in messages
        if isinstance(message, ChatMessageAssistant)
        for call in message.tool_calls or []
        if call.id not in failed
    )


def loaded_skill(spec: dict[str, Any], messages: list[ChatMessage]) -> bool:
    """Pass when the run loaded the skill the grader names."""
    return loaded(messages, spec["skill"])
