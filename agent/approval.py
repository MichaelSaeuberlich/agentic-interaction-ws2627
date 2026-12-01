"""Approval dialog and report for irreversible tools. Everything goes to standard error,
so that standard output carries nothing but the final answer."""
import json
import sys

YES_ANSWERS = {"y", "yes", "j", "ja"}


def _say(text: str = "", end: str = "\n") -> None:
    print(text, end=end, file=sys.stderr, flush=True)


def _read_answer() -> str:
    """Read one line from stdin. No input (EOF, closed or missing stdin) counts as ''."""
    try:
        line = sys.stdin.readline()
    except (OSError, ValueError, AttributeError):
        line = ""
    if not line.endswith("\n"):
        _say()  # the user did not press Enter: finish the prompt line
    return line.strip().lower()


def request_approval(name: str, args: dict, auto_approve: bool) -> tuple[bool, bool]:
    """Show the planned action and ask. Returns (approved, automatic).

    Only y / yes / j / ja approve. Everything else, including an empty line and no input at all,
    is a denial.
    """
    _say()
    _say("PLAN - the agent wants to carry out an action that cannot be undone:")
    _say(f"  {name}")
    for key, value in args.items():
        _say(f"    {key}: {value}")

    if auto_approve:
        _say("AUTO_APPROVE=1: approved without asking.")
        return True, True

    _say("Carry out this action? [y/N] ", end="")
    approved = _read_answer() in YES_ANSWERS
    if not approved:
        _say("Not approved. Nothing was done.")
    return approved, False


def report_execution(name: str, args: dict, result: dict) -> None:
    """Report after an irreversible action was carried out (same in both conditions)."""
    _say()
    if "error" in result:
        _say(f"REPORT - {name} failed: {result['error']}")
    else:
        _say(f"REPORT - {name} was carried out. Result: {json.dumps(result, ensure_ascii=False)}")