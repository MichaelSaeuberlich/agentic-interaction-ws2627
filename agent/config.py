"""Configuration: reads .env and environment variables. No default values in code."""
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

REQUIRED = ("OPENAI_BASE_URL", "MODEL", "OPENAI_API_KEY", "DATA_BASE_URL")
CONDITIONS = ("preview", "direct")


@dataclass(frozen=True)
class Config:
    base_url: str
    model: str
    api_key: str
    data_base_url: str
    condition: str       # "preview" or "direct"
    auto_approve: bool   # only has an effect in "preview"


def load_config() -> Config:
    # CONDITION and AUTO_APPROVE are read BEFORE load_dotenv(): they only count when they are
    # set in the real environment for this run. A forgotten line in .env must never silently
    # decide which study condition runs (or approve actions without asking).
    condition = os.environ.get("CONDITION", "").strip()
    auto_approve = os.environ.get("AUTO_APPROVE", "").strip() == "1"

    if condition not in CONDITIONS:
        shown = repr(condition) if condition else "not set"
        print(
            f"Error: CONDITION must be 'preview' or 'direct' (currently: {shown}).\n"
            "Set it as an environment variable for this run (it is not read from .env), e.g.\n"
            '  bash/zsh:    CONDITION=preview python -m agent "..."\n'
            '  PowerShell:  $env:CONDITION = "preview"; python -m agent "..."',
            file=sys.stderr,
        )
        sys.exit(1)

    # The .env file lives in the repository root (one level above agent/).
    env_file = Path(__file__).resolve().parent.parent / ".env"
    # override=False (the default): variables that are already set take precedence.
    load_dotenv(env_file)

    values = {name: os.environ.get(name, "").strip() for name in REQUIRED}
    # An empty value counts as missing.
    missing = [name for name, value in values.items() if not value]
    if missing:
        print(
            f"Error: missing settings: {', '.join(missing)}\n"
            "Define them in .env (template: .env.example) or set them as environment variables.",
            file=sys.stderr,
        )
        sys.exit(1)

    return Config(
        base_url=values["OPENAI_BASE_URL"],
        model=values["MODEL"],
        api_key=values["OPENAI_API_KEY"],
        # Strip a trailing slash to avoid double slashes when building URLs.
        data_base_url=values["DATA_BASE_URL"].rstrip("/"),
        condition=condition,
        auto_approve=auto_approve,
    )