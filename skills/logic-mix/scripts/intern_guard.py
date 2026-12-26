#!/usr/bin/env python3
"""Hook for the logic-intern agent: its shell may run intern.py and nothing else.

Claude Code sends the tool call as JSON on stdin. Exit 2 refuses it, and the agent sees the message.
"""
import json
import re
import shlex
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().with_name("intern.py")


def problem(call):
    if call.get("tool_name") == "SubagentHandback":  # only delivers its report to the caller
        return None
    if call.get("tool_name") != "Bash":
        return "the intern has only the shell"
    command = str(call.get("tool_input", {}).get("command", ""))
    home = command.startswith("uv run ~/")  # the one ~ allowed: the shell turns it into the home folder
    bare = re.sub(r"'[^']*'", " x ", command.replace("~", "", 1) if home else command)  # what the shell would interpret
    if re.search(r"[^\w ./=:,@+-]", bare) or "\n" in command or "\r" in command:
        return ("one plain command on one line; put names, paths with spaces and the list in single quotes "
                "(an apostrophe inside is \\u0027 in JSON)")
    words = shlex.split(command)
    if home:
        words[2] = str(Path(words[2]).expanduser())
    if words[:2] != ["uv", "run"] or len(words) < 4 or Path(words[2]).resolve() != SCRIPT:
        return f"only: uv run {SCRIPT} --record <file> list | plan | run"
    if call["tool_input"].get("run_in_background"):
        return "not in the background"
    if "run" in words[3:] and call["tool_input"].get("timeout") != 600000:
        return "give a run the timeout 600000, so that it is not cut off in the middle of the list"
    return None


if __name__ == "__main__":
    try:
        why = problem(json.load(sys.stdin))
    except Exception as error:  # anything unexpected is a refusal, never a pass
        why = f"cannot read the call: {error}"
    if why:
        print(f"refused: {why}", file=sys.stderr)
        sys.exit(2)
