"""The company's rules ("prices are valid 90 days; longer needs the VP of Sales"): each has its words, one approver (a role)
or "no exceptions", and an on/off switch. The file is `runs/_company/rules.json`; a missing file is an empty list.

IDs are `r<n>`, stable, and never reused after a delete (`next` counts on). Every change is validated here and refused with
the reason; nothing is accepted and quietly fixed, except the spelling of an approver, which joins an existing one."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime

from ..domain.errors import Refused
from ..domain.types import Json
from ..store import Layout, locked, read_json_or, write_json


class RuleNotFound(LookupError):
    """No rule has this ID."""


@dataclass(frozen=True)
class Rule:
    id: str
    name: str
    words: str
    approver: str  # "" when `no_exceptions`
    no_exceptions: bool
    on: bool
    edited_at: str

    def to_json(self) -> dict[str, Json]:
        return {"id": self.id, "name": self.name, "words": self.words, "approver": self.approver,
                "no_exceptions": self.no_exceptions, "on": self.on, "edited_at": self.edited_at}


@dataclass(frozen=True)
class Approver:
    role: str
    rules: int


@dataclass(frozen=True)
class RulesView:
    rules: list[Rule]
    approvers: list[Approver]  # the roles any rule uses, on or off: most rules first, then by name
    changed_at: str


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _squash(role: str) -> str:
    """A role as compared: lower case, no spaces."""
    return "".join(role.split()).casefold()


def _rule_from(raw: Json) -> Rule:
    if not isinstance(raw, dict):
        raise ValueError("a rule is not an object")
    return Rule(id=str(raw["id"]), name=str(raw["name"]), words=str(raw["words"]), approver=str(raw.get("approver", "")),
                no_exceptions=bool(raw.get("no_exceptions", False)), on=bool(raw.get("on", True)), edited_at=str(raw.get("edited_at", "")))


def _approvers(rules: list[Rule]) -> list[Approver]:
    counts: dict[str, int] = {}
    for r in rules:
        if r.approver:
            counts[r.approver] = counts.get(r.approver, 0) + 1
    return [Approver(role, n) for role, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]


class RuleBook:
    """The rules of the company, read from and written to the runs folder."""

    def __init__(self, layout: Layout) -> None:
        self._layout = layout

    def _read(self) -> tuple[list[Rule], str, int]:
        raw = read_json_or(self._layout.company_rules, {})
        if not isinstance(raw, dict):
            return [], "", 1
        items = raw.get("rules")
        rules = [_rule_from(x) for x in items] if isinstance(items, list) else []
        nxt = raw.get("next")
        return rules, str(raw.get("changed_at", "")), nxt if isinstance(nxt, int) else len(rules) + 1

    def _write(self, rules: list[Rule], nxt: int) -> None:
        write_json(self._layout.company_rules, {"rules": [r.to_json() for r in rules], "changed_at": _now(), "next": nxt})

    def view(self) -> RulesView:
        rules, changed_at, _ = self._read()
        return RulesView(rules, _approvers(rules), changed_at)

    def get(self, rule_id: str) -> Rule:
        return self._find(self._read()[0], rule_id)

    def add(self, *, name: str, words: str, approver: str, no_exceptions: bool, on: bool = True) -> Rule:
        with locked(self._layout.company_lock):
            rules, _, nxt = self._read()
            n, w, a = self._checked(rules, name=name, words=words, approver=approver, no_exceptions=no_exceptions)
            rule = Rule(id=f"r{nxt}", name=n, words=w, approver=a, no_exceptions=no_exceptions, on=on, edited_at=_now())
            self._write([*rules, rule], nxt + 1)
            return rule

    def change(self, rule_id: str, *, name: str, words: str, approver: str, no_exceptions: bool, on: bool) -> Rule:
        with locked(self._layout.company_lock):
            rules, _, nxt = self._read()
            old = self._find(rules, rule_id)
            n, w, a = self._checked([r for r in rules if r.id != rule_id], name=name, words=words, approver=approver, no_exceptions=no_exceptions)
            rule = replace(old, name=n, words=w, approver=a, no_exceptions=no_exceptions, on=on, edited_at=_now())
            self._write([rule if r.id == rule_id else r for r in rules], nxt)
            return rule

    def delete(self, rule_id: str) -> None:
        with locked(self._layout.company_lock):
            rules, _, nxt = self._read()
            self._find(rules, rule_id)
            self._write([r for r in rules if r.id != rule_id], nxt)

    @staticmethod
    def _find(rules: list[Rule], rule_id: str) -> Rule:
        for r in rules:
            if r.id == rule_id:
                return r
        raise RuleNotFound(f"no company rule {rule_id}")

    @staticmethod
    def _checked(others: list[Rule], *, name: str, words: str, approver: str, no_exceptions: bool) -> tuple[str, str, str]:
        """The name, words and approver of a rule, trimmed, or `Refused` saying which one is wrong. The approver takes the spelling of one a rule
        already has when the two differ only in case and spaces."""
        name, words, approver = name.strip(), words.strip(), approver.strip()
        if not name:
            raise Refused("name must not be empty: give the rule a short name")
        if not words:
            raise Refused("words must not be empty: write the rule in plain words")
        if approver and no_exceptions:
            raise Refused("a rule has either an approver or no_exceptions, not both: clear the approver, or set no_exceptions to false")
        if not approver and not no_exceptions:
            raise Refused("a rule needs an approver, or no_exceptions set to true")
        if approver:
            known = {_squash(r.approver): r.approver for r in others if r.approver}
            approver = known.get(_squash(approver), approver)
        return name, words, approver
