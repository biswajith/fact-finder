"""What the Bids-page chat's two tools say about themselves: the entries of `prompts/home-tools.md`."""

from __future__ import annotations

from ...text.templates import load_sections

TEXTS = load_sections("fact_extractor.chat", "prompts/home-tools.md", names=("LIST_BIDS", "GET_COMPANY_RULES"), slots={"LIST_BIDS": ("keys",)})
