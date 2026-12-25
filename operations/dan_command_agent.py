"""Provider-guided tool selection with a bounded, read-only recovery pass."""
import hashlib
import json
import re
import sqlite3

from dan_agent_memory import setting


def run_command(home, request, tools, complete):
    key = hashlib.sha256(" ".join(request.casefold().split()).encode()).hexdigest()

    def remember(value=None, *, delete=False):
        try:
            return setting(home, "verified_command_tool", key, value=value, delete=delete)
        except sqlite3.Error:
            return None

    cached = remember()
    failed = {}
    for attempt in range(2):
        if attempt == 0 and cached in tools and not tools[cached][2]:
            name, argument = cached, ""
        else:
            prompt = json.dumps({
                "request": request,
                "available_tools": {name: spec[0] for name, spec in tools.items()},
                "previous_failures": failed,
            })
            try:
                answer = complete(prompt).strip()
                fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", answer, re.I | re.S)
                decision = json.loads(fenced[1] if fenced else answer)
                name = decision.get("tool")
                argument = decision.get("argument", "")
            except (AttributeError, TypeError, ValueError, RuntimeError, OSError):
                return None if not failed else "I couldn't find an alternative tool. " + next(iter(failed.values()))
            if name == "clarify":
                question = decision.get("question")
                if isinstance(question, str) and question.strip():
                    return question.strip()[:300]
                return "What should I use as the input for this task?"
            if not isinstance(name, str) or name not in tools or not isinstance(argument, str):
                return None if not failed else "I couldn't verify a result. " + next(iter(failed.values()))
        _, execute, argument_required = tools[name]
        if argument_required and not argument.strip():
            return "Which file should I use?"
        if name in failed:
            return failed[name]
        try:
            result = execute(argument)
            if not isinstance(result, str) or not result.strip():
                raise ValueError("The selected tool returned no result.")
        except (OSError, ValueError, RuntimeError) as error:
            if name == cached:
                remember(delete=True)
            failed[name] = str(error)[:250]
            continue
        if not argument_required:
            remember(name)
        return result
    return "I couldn't verify a result. " + " ".join(failed.values())


def is_action_request(text):
    return bool(re.match(
        r"^(?:(?:please|can you|could you|i need you to)\s+)*"
        r"(?:check|inspect|analy[sz]e|summari[sz]e|find|show|list|tell|compare|"
        r"run|prepare|review|work out|figure out|help me|plan|organize)\b", text.strip(), re.I))
