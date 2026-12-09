"""The one place the environment is read.

`Settings.load()` reads the environment into a frozen value. The entry points (the CLI and `create_app`) read it once and pass
it down; a chat or model client built without one calls `Settings.load()` itself. No other module reads `os.environ` (a test
enforces it). A `.env` file fills only what the environment leaves unset.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path

DEFAULT_MODEL = "gpt-6-luna"
DEFAULT_PROVIDER = "openai"
PROVIDERS = ("openai", "anthropic")  # who serves extraction, chat, summaries and picture reading
DEFAULT_MODELS = {"openai": DEFAULT_MODEL, "anthropic": "claude-haiku-5-5"}
MODEL_PREFIXES = {"openai": "gpt-", "anthropic": "claude-"}
DEFAULT_DECISIONS_MODEL = "gpt-6-luna"  # the only model the Decisions API serves
DEFAULT_COMPOSE_EFFORT = "low"
DEFAULT_APPROVAL = "risky"
APPROVALS = ("risky", "always", "never")  # when a plan that lists its changes waits for a yes
DEFAULT_RUNS_DIR = "runs"
DEFAULT_EMBED_MODEL = "text-embedding-3-small"  # the chat's search by meaning; "off" switches it off
DEFAULT_CARD_SLOTS = 6  # Overview cards written at once across all bids (three at once for one bid: chat/card_runner.py)

ENV_PROVIDER = "FACT_EXTRACTOR_PROVIDER"
ENV_MODEL = "FACT_EXTRACTOR_MODEL"
ENV_DECISIONS_MODEL = "FACT_EXTRACTOR_DECISIONS_MODEL"
ENV_ANNOTATOR_MODEL = "FACT_EXTRACTOR_ANNOTATOR_MODEL"  # the second annotator of the unit label set; empty: the extraction model
ENV_COMPOSE_EFFORT = "FACT_EXTRACTOR_CHAT_COMPOSE_EFFORT"
ENV_APPROVAL = "FACT_EXTRACTOR_CHAT_PLAN_APPROVAL"
ENV_PLANNING = "FACT_EXTRACTOR_CHAT_PLANNING"  # no longer read; any value but `plan` is refused
ENV_RUNS = "FACT_EXTRACTOR_RUNS"
ENV_EMBED_MODEL = "FACT_EXTRACTOR_EMBED_MODEL"
ENV_CARD_SLOTS = "FACT_EXTRACTOR_CARD_SLOTS"
ENV_BREAKDOWN = "FACT_EXTRACTOR_CHAT_BREAKDOWN"  # "off": the planner gets no breakdown of the question
ENV_API_KEY = "OPENAI_API_KEY"
ENV_ANTHROPIC_KEY = "ANTHROPIC_API_KEY"
PROVIDER_KEYS = {"openai": ENV_API_KEY, "anthropic": ENV_ANTHROPIC_KEY}


@dataclass(frozen=True)
class Settings:
    """Everything the environment configures."""

    provider: str = DEFAULT_PROVIDER
    model: str = DEFAULT_MODEL
    decisions_model: str = DEFAULT_DECISIONS_MODEL
    annotator_model: str = ""  # the second annotator of eval/annotate.py; "" means the extraction model
    compose_effort: str | None = DEFAULT_COMPOSE_EFFORT  # None: the chat has no compose step
    planning_approval: str = DEFAULT_APPROVAL
    runs_dir: Path = Path(DEFAULT_RUNS_DIR)
    has_api_key: bool = False  # the chosen provider's key is set (OPENAI_API_KEY or ANTHROPIC_API_KEY)
    has_anthropic_key: bool = False
    model_set: bool = False  # FACT_EXTRACTOR_MODEL was set, so a change of provider keeps it
    has_openai_key: bool = False  # OPENAI_API_KEY is set: the Decisions API and the embeddings stay on OpenAI
    embed_model: str = DEFAULT_EMBED_MODEL  # "": the chat searches by words only
    card_slots: int = DEFAULT_CARD_SLOTS  # Overview cards written at once across all bids
    chat_breakdown: bool = False  # a new question is broken into parts first (chat/breakdown.py); on from the environment

    @classmethod
    def load(cls, environ: Mapping[str, str] | None = None) -> Settings:
        """Read the settings from `environ` (the process environment when not given)."""
        return cls.from_mapping(dict(os.environ if environ is None else environ))

    @property
    def api_key_name(self) -> str:
        """The environment variable of the chosen provider's key, for messages."""
        return PROVIDER_KEYS[self.provider]

    def with_provider(self, name: str) -> Settings:
        """These settings with another provider: its default model (unless `FACT_EXTRACTOR_MODEL` was set) and its key check."""
        provider = _provider(name)
        if provider == self.provider:
            return self
        model = self.model if self.model_set else DEFAULT_MODELS[provider]
        _check_model(provider, model)
        key = self.has_openai_key if provider == "openai" else self.has_anthropic_key
        return replace(self, provider=provider, model=model, has_api_key=key)

    @classmethod
    def from_mapping(cls, env: Mapping[str, str]) -> Settings:
        _planning(env.get(ENV_PLANNING))
        provider = _provider(env.get(ENV_PROVIDER))
        model = env.get(ENV_MODEL) or DEFAULT_MODELS[provider]
        _check_model(provider, model)
        return cls(
            provider=provider,
            model=model,
            model_set=bool(env.get(ENV_MODEL)),
            decisions_model=env.get(ENV_DECISIONS_MODEL) or DEFAULT_DECISIONS_MODEL,
            annotator_model=(env.get(ENV_ANNOTATOR_MODEL) or "").strip(),
            compose_effort=_compose_effort(env.get(ENV_COMPOSE_EFFORT)),
            planning_approval=_approval(env.get(ENV_APPROVAL)),
            runs_dir=Path(env.get(ENV_RUNS) or DEFAULT_RUNS_DIR),
            has_api_key=bool(env.get(PROVIDER_KEYS[provider])),
            has_openai_key=bool(env.get(ENV_API_KEY)),
            has_anthropic_key=bool(env.get(ENV_ANTHROPIC_KEY)),
            embed_model=_embed_model(env.get(ENV_EMBED_MODEL)),
            card_slots=_card_slots(env.get(ENV_CARD_SLOTS)),
            chat_breakdown=(env.get(ENV_BREAKDOWN) or "on").strip().lower() not in ("off", "none", "0", "false"),
        )


def _provider(value: str | None) -> str:
    text = (value or "").strip().lower() or DEFAULT_PROVIDER
    if text not in PROVIDERS:
        raise ValueError(f"{ENV_PROVIDER} must be {', '.join(PROVIDERS)}, not {text!r}")
    return text


def _check_model(provider: str, model: str) -> None:
    """A model of the other provider's family is refused: it would fail at the first call."""
    for other, prefix in MODEL_PREFIXES.items():
        if other != provider and model.startswith(prefix):
            raise ValueError(f"{ENV_MODEL}={model!r} is a {other} model, but the provider is {provider}")


def _embed_model(value: str | None) -> str:
    """The embedding model of the chat's search by meaning; "off" or "none" switches it off (words only)."""
    text = (DEFAULT_EMBED_MODEL if value is None else value).strip()
    return "" if text.lower() in ("", "off", "none") else text


def _card_slots(value: str | None) -> int:
    """How many Overview cards are written at once across all bids: a whole number from 1 to 32."""
    if not (value or "").strip():
        return DEFAULT_CARD_SLOTS
    try:
        n = int(str(value).strip())
    except ValueError:
        n = 0
    if not 1 <= n <= 32:
        raise ValueError(f"{ENV_CARD_SLOTS} must be a whole number from 1 to 32, not {str(value).strip()!r}")
    return n


def _compose_effort(value: str | None) -> str | None:
    """The reasoning effort of the chat's compose step; "off", "none" or empty switches the step off."""
    text = (DEFAULT_COMPOSE_EFFORT if value is None else value).strip().lower()
    return None if text in ("", "off", "none") else text


def _approval(value: str | None) -> str:
    text = (value or "").strip().lower() or DEFAULT_APPROVAL
    if text not in APPROVALS:
        raise ValueError(f"{ENV_APPROVAL} must be {', '.join(APPROVALS)}, not {text!r}")
    return text


def _planning(value: str | None) -> None:
    """The chat has one mode: every message gets a plan. A setting left over from a mode that is gone fails loudly instead of
    running as another one."""
    old = (value or "").strip().lower()
    if old not in ("", "plan"):
        raise ValueError(f"{ENV_PLANNING}={old!r}: that mode is gone; every message gets a plan "
                         f"(unset it, and use {ENV_APPROVAL} for when a plan waits)")


def read_dotenv(path: str | Path) -> dict[str, str]:
    """The values of a `.env` file (see `parse_dotenv`). A missing file gives no values."""
    try:
        return parse_dotenv(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def parse_dotenv(content: str) -> dict[str, str]:
    """The `KEY=value` lines of a `.env` file (an optional `export `, quotes around the value are dropped)."""
    out: dict[str, str] = {}
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.removeprefix("export ").split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        out[key.strip()] = value
    return out


def apply_dotenv(path: str | Path = ".env") -> None:
    """Put the `.env` values into the process environment where it has none (what `fact-extractor` does
    first, so the SDKs that read `OPENAI_API_KEY` themselves find it)."""
    for key, value in read_dotenv(path).items():
        os.environ.setdefault(key, value)


def export_runs_dir(path: str | Path) -> None:
    """Tell a process started later (the reloading server) which runs folder to use."""
    os.environ[ENV_RUNS] = str(path)
