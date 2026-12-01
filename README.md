# agentic-interaction-ws2627

## Exercise 5: Plan preview and direct execution

The agent has a tool `create_event` that writes an appointment to `var/calendar.jsonl`
(one JSON line per appointment, same fields as the mock data; `var/` is not committed).
The mock calendar is never changed, so `get_calendar_day` does not show created appointments.

### Start

`CONDITION` is required and is read from the real environment only (not from `.env`).
Without it, or with any value other than `preview` or `direct`, the agent stops with an error.

    # bash / zsh
    CONDITION=preview python -m agent "Block one hour of buffer for me on 29 Oct 2026 at 17:00."
    CONDITION=direct  python -m agent "Block one hour of buffer for me on 29 Oct 2026 at 17:00."

    # PowerShell
    $env:CONDITION = "preview"; python -m agent "Block one hour of buffer for me on 29 Oct 2026 at 17:00."
    $env:CONDITION = "direct";  python -m agent "Block one hour of buffer for me on 29 Oct 2026 at 17:00."

- `preview`: the plan (tool and arguments) is shown on stderr and the agent asks `[y/N]`
  before every irreversible action, one at a time. Only `y`, `yes`, `j`, `ja` approve;
  anything else, including no input, is a denial. The model receives the denial as tool result.
- `direct`: the action is executed without asking.
- In both conditions a report is printed to stderr after an executed action. Only the final
  answer goes to stdout.
- `AUTO_APPROVE=1` approves in `preview` without asking (for tests; also environment only).

Which tools are irreversible is defined in one place: `IRREVERSIBLE_TOOLS` in `agent/tools.py`.
The system prompt, tools and model are identical in both conditions.

### Log

Every line has the field `condition`. In `preview`, `approval_request` is followed by
`approval_granted` or `approval_denied` (`duration_ms` = time the user took, `auto` = AUTO_APPROVE).
A denial is logged as `ok: true` (it is a valid result, like a 404); `ok: false` is for technical errors.

### Amershi guidelines violated by the approval dialog

DRAFT, please check the numbering and wording against the lecture and make it your own:
The dialog violates G11 (make clear why the system did what it did): it shows what the agent wants
to do, but not why it chose these values. It also violates G9 (support efficient correction): the user
can only say yes or no, cannot change e.g. the time in the dialog, and a "no" does not tell the model why.