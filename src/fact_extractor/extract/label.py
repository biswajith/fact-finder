"""LABEL: for every unit a code (or `=` it continues the unit before, `-` it states no point), flags, for a unit
that states one value its key and value, and the names the unit mentions. The task text, the parse, and the vote over the passes.

The votes decide. With no majority the unit keeps the code that comes first in the playbook's precedence: a
missed fact costs more than an extra one. Flags are kept when most of the passes that agree on the code gave
them. A key is kept when most passes gave one; the key most passes chose wins, and so does the value most of
them wrote (the longest on a tie, so a date keeps its time). A name is kept when most passes gave it, under the
fullest spelling any pass wrote.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from ..domain.names import mention_key
from ..playbooks import Playbook

CONTINUES, NOTHING, NO_ANSWER = "=", "-", "?"

# Keys every bid has. A value stated under one of these in the RFP, a call and the team's notes is found
# again by the key alone, with no step that matches documents to each other.
STANDARD_KEYS = (
    "solicitation.number", "proposal.due", "questions.due", "answers.issued", "intent-to-bid.due",
    "pre-proposal-meeting.date", "shortlist.notice-date", "presentations.date", "award.date",
    "contract.start", "contract.term", "contract.renewal-term", "go-live.date", "proposal.validity-period",
    "proposal.page-limit", "proposal.copies", "budget.amount", "payment.terms", "termination.notice-period",
    "warranty.period", "retainage.rate", "liquidated-damages.amount", "performance-bond.amount",
    "bid-bond.amount", "general-liability-insurance.limit", "professional-liability-insurance.limit",
    "cyber-insurance.limit", "price.weight", "buyer.contact",
)

Label = tuple[tuple[str, ...], tuple[str, ...]]  # (codes or one of = -, flags)
KeyValue = tuple[str, str]
Names = tuple[str, ...]


# The version of each layer's prompt when LABEL runs split (Config.layers == "split"). Change one when its task text
# changes; the stored report names them (pipeline._report).
LABEL_LAYER, KEY_LAYER, MENTIONS_LAYER = "label-1", "key-1", "mentions-1"


def key_rules(pb: Playbook, known: Mapping[str, str] | None = None, *, alone: bool = False) -> str:
    """`known`: the keys the bid's other documents already use, each with a value it was given, so this
    document names the same value the same way. `alone`: the unit's label is not shown (the KEY layer)."""
    noun = pb.noun
    none = ("A unit that only continues the point of the unit before it, or states no point, gets none." if alone
            else f"Units labelled {CONTINUES} or {NOTHING} get none.")
    used = ""
    if known:
        used = ("\nThe other documents of this bid already use the keys below, each shown with a value it was given. "
                "When the unit states that same value, or a different figure for it, use that key: "
                + "; ".join(f"{k}={v}" for k, v in known.items()) + ".")
    return f"""key=value is empty for most units. Fill it only when the unit states one value that another document, or another place in this one, could state differently: a date or deadline, an amount of money, a count, a duration, a rate or weight, a limit, or the person or organisation in a named role. A unit that states a rule, a description or a list gets none. When a unit states several such values, give the one the unit is mainly about. {none}
key names what the value is the value of, as thing.attribute, in lowercase English words joined by hyphens: first the thing, as {noun} names it and without the buyer's name, then what is measured or dated. Two statements of the same value must get the same key, whatever their wording and whoever makes them: name the value, not the sentence, and never put the value itself, a speaker or a source in the key. Use one of these keys when it fits: {", ".join(STANDARD_KEYS)}. Otherwise make one the same way. A value of one module, site, phase, lot or role takes that name as its thing, for example warehouse-module.users.
value is the value alone with its unit of measure, as {noun} gives it but with every number in digits (sixty users is 60 users); a date as YYYY-MM-DD, with the time and time zone when given. When the unit says the value is not yet set, write what it says, for example TBD. Never use the | character in it.{used}"""


def mention_rules(*, alone: bool = False) -> str:
    """`alone`: the unit's label is not shown (the MENTIONS layer)."""
    last = (f"A unit labelled {NOTHING} gets none; a unit labelled {CONTINUES} gets the names it adds." if not alone else
            "A unit that states no point gets none; a unit that only continues the point of the unit before it gets the names it adds.")
    return f"""mentions is empty or the names the unit refers to, separated by ;. A name is a particular person, organisation, team, department, office, product, system or site, and a module, workstream, function or phase of the work, also when it is written in lowercase as a common noun (for example the fleet maintenance workstream, or permitting when the scope has a permitting module). Name the bidder's own staff, partners and competitors too. Give every such name the unit refers to, also one it mentions only in passing while it is about something else. Write each name as fully as the unit or the units just before it give it, so a person named in full once is named in full again, and keep the words of the source otherwise. Leave out the buyer and the bidder when they appear only as the two parties (the buyer, the city, we, the proponent), and leave out roles that name no one in particular (the contractor, evaluators, staff). {last}"""


def label_task(ids: Sequence[str], pb: Playbook, *, keys: bool = True, known: Mapping[str, str] | None = None) -> str:
    flags = pb.flags
    return f"""TASK LABEL
Write exactly one line for each of these {len(ids)} units, in this order:
{", ".join(ids)}

Line format: ID|LABEL|flags{"|key=value|mentions" if keys else ""}
LABEL is one of:
- a category code, when the unit states a point;
- {CONTINUES} when the unit only continues, qualifies, or repeats the point of a unit shortly before it;
- {NOTHING} when the unit states no point.
A unit that makes two separate points of two categories gets both codes joined by +, the main one first, for example X+D. This is rare.
flags is empty or a comma-separated list of: {", ".join(flags)}. Decide each flag for each unit on its own. Units labelled {CONTINUES} or {NOTHING} carry no flags.
{key_rules(pb, known) + chr(10) + mention_rules() + chr(10) if keys else ""}Read each unit with the units around it before you label it.
After the last line write: END|number of lines"""


def _layer_task(name: str, ids: Sequence[str], *, line: str, rules: str) -> str:
    return f"""TASK {name}
Write exactly one line for each of these {len(ids)} units, in this order:
{", ".join(ids)}

Line format: {line}
{rules}
Read each unit with the units around it before you answer.
After the last line write: END|number of lines"""


def key_task(ids: Sequence[str], pb: Playbook, *, known: Mapping[str, str] | None = None) -> str:
    """The KEY layer: `ID|key=value` for each unit, with no label (split mode)."""
    return _layer_task("KEY", ids, line="ID|key=value", rules=key_rules(pb, known, alone=True))


def mentions_task(ids: Sequence[str]) -> str:
    """The MENTIONS layer: `ID|mentions` for each unit, with no label (split mode)."""
    return _layer_task("MENTIONS", ids, line="ID|mentions", rules=mention_rules(alone=True))


# --- parsing ------------------------------------------------------------------------------


def label_of(codes: Sequence[str], given: Iterable[str], pb: Playbook) -> Label | None:
    """One unit's (codes, flags) from the codes and flags an answer gave, or None when the codes are not allowed: none,
    an unknown one, three, or `=` or `-` mixed with a code. Flags are kept only on a coded unit, in the playbook's order."""
    special = set(codes) & {CONTINUES, NOTHING}
    if not codes or len(codes) > 2 or (special and len(codes) > 1) or not all(c in pb.codes or c in special for c in codes):
        return None
    flags = tuple(f for f in pb.flags if f in {x.strip().lower() for x in given})
    return tuple(codes), flags if codes[0] in pb.codes else ()


def parse_labels(text: str, ids: Sequence[str], pb: Playbook) -> dict[str, Label]:
    """Each unit's codes and flags from the lines of a LABEL answer. A line with an unknown code, three codes,
    `=` or `-` mixed with a code, or for a unit not asked about, is dropped."""
    want = set(ids)
    out: dict[str, Label] = {}
    for line in text.splitlines():
        p = [x.strip() for x in line.split("|")]
        uid = p[0].strip("[]")
        if len(p) < 2 or uid not in want:
            continue
        label = label_of([c for c in p[1].upper().replace(" ", "").split("+") if c], (p[2] if len(p) > 2 else "").split(","), pb)
        if label is not None:
            out[uid] = label
    return out


_KEY_PART = re.compile(r"[^a-z0-9]+")


def clean_key(text: str) -> str:
    """A key as stored: `thing.attribute`, lowercase words joined by hyphens. "" when it is not one."""
    parts = [_KEY_PART.sub("-", p.lower()).strip("-") for p in text.strip().strip("`").split(".")]
    return ".".join(parts) if len(parts) >= 2 and all(parts) else ""


def _tail(line: str, at: int) -> tuple[str, list[str]]:
    """A line's unit ID and its fields from `at` on. A model sometimes writes one `|` too many, or the END line on the
    line of the last unit, so the fields are read by what they hold and not only by where they sit."""
    p = [x.strip() for x in line.split("|")]
    rest = p[at:]
    return p[0].strip("[]"), rest[:rest.index("END")] if "END" in rest else rest


def _key_value(field_text: str) -> KeyValue | None:
    name, sep, value = field_text.partition("=")
    key, value = clean_key(name), " ".join(value.split())
    return (key, value) if sep and key and value else None


def parse_keys(text: str, ids: Sequence[str], *, at: int = 3) -> dict[str, KeyValue]:
    """(key, value) for the units an answer gave one: the fourth field of a LABEL line (the second of a KEY line),
    `key=value`, or the first later field that holds one."""
    want = set(ids)
    out: dict[str, KeyValue] = {}
    for line in text.splitlines():
        uid, rest = _tail(line, at)
        found = next((kv for kv in map(_key_value, rest) if kv), None) if uid in want else None
        if found:
            out[uid] = found
    return out


def _names_of(fields: Iterable[str]) -> Names:
    """The names of the `mentions` fields of one line, each once (by `mention_key`), as written."""
    seen: set[str] = set()
    out: list[str] = []
    for n in (n for f in fields for n in f.split(";")):
        n = " ".join(n.split()).strip(" .,")
        k = mention_key(n)
        if k and k not in seen and len(n) <= 80:
            seen.add(k)
            out.append(n)
    return tuple(out)


def parse_mentions(text: str, ids: Sequence[str], *, at: int = 4) -> dict[str, Names]:
    """The names an answer gave each unit, separated by ;: the fifth field of a LABEL line (the second of a MENTIONS
    line) and any field after it, since an extra `|` moves the names one field on. A field that is a `key=value` is not names."""
    want = set(ids)
    out: dict[str, Names] = {}
    for line in text.splitlines():
        uid, rest = _tail(line, at)
        names = _names_of(f for f in rest if not _key_value(f)) if uid in want else ()
        if names:
            out[uid] = names
    return out


def covered(text: str, ids: Sequence[str], pb: Playbook) -> int:
    """How many of the units a LABEL answer has a usable line for."""
    return len(parse_labels(text, ids, pb))


def answered(text: str, ids: Sequence[str]) -> int:
    """How many of the units a KEY or MENTIONS answer has a line for (an empty field is an answer)."""
    want = set(ids)
    return len({ln.split("|")[0].strip().strip("[]") for ln in text.splitlines() if "|" in ln} & want)


# --- votes --------------------------------------------------------------------------------


@dataclass
class Voted:
    label: str  # a code, "=", "-" or "?"
    also: str | None
    flags: list[str]
    votes: list[str]
    key: str = ""  # what the unit's value is the value of (`thing.attribute`), or "" when it states none
    value: str = ""
    key_votes: list[str] = field(default_factory=list)  # the key each labelling pass gave, "" for none
    mentions: list[str] = field(default_factory=list)  # the names most passes said the unit mentions

    @property
    def agreed(self) -> bool:
        return len(set(self.votes)) == 1


def _rank(label: str, pb: Playbook) -> int:
    order = pb.precedence
    return order.index(label) if label in order else len(order) + (CONTINUES, NOTHING, NO_ANSWER).index(label)


def vote_key(got: Sequence[KeyValue | None]) -> KeyValue:
    """The key and value of one unit from what each pass gave it. A unit has a key when most passes gave
    one; the key is the one most passes chose (the earliest pass on a tie), and the value is the one most
    of those passes wrote (the longest on a tie, so a date keeps its time)."""
    given = [g for g in got if g]
    if len(given) * 2 <= len(got):
        return "", ""
    count = Counter(k for k, _ in given)
    first_seen = [k for k, _ in given]
    key = max(count, key=lambda k: (count[k], -first_seen.index(k)))
    vals = Counter(v for k, v in given if k == key)
    return key, max(vals, key=lambda v: (vals[v], len(v)))


def vote_mentions(got: Sequence[Names | None]) -> list[str]:
    """The names most passes gave a unit, in the order the first pass that gave each wrote them; a name keeps the
    fullest spelling given for it."""
    count: Counter[str] = Counter()
    spelled: dict[str, str] = {}
    for names in got:
        count.update(list(dict.fromkeys(mention_key(x) for x in names or ())))
        for x in names or ():
            k = mention_key(x)
            if len(x) > len(spelled.get(k, "")):
                spelled[k] = x
    return [spelled[k] for k in count if count[k] * 2 > len(got)]


def _main_label(got: Sequence[Label | None], pb: Playbook) -> tuple[str, list[str]]:
    """The code most passes gave (ties go to the earlier code in the precedence), and every pass's code."""
    mains = [g[0][0] if g else NO_ANSWER for g in got]
    count = Counter(mains).most_common()
    return min((m for m, n in count if n == count[0][1]), key=lambda m: _rank(m, pb)), mains


def _vote_unit(got: Sequence[Label | None], uid: str, pb: Playbook, *, keys: Sequence[Mapping[str, KeyValue]] | None,
               mentions: Sequence[Mapping[str, Names]] | None = None) -> Voted:
    main, mains = _main_label(got, pb)
    same = [g for g in got if g and g[0][0] == main]
    seconds = Counter(g[0][1] for g in same if len(g[0]) > 1).most_common(1)
    also = seconds[0][0] if seconds and seconds[0][1] * 2 > len(same) else None
    flags = [f for f in pb.flags if sum(f in g[1] for g in same) * 2 > len(same)]
    voted = Voted(main, also, flags if main in pb.codes else [], mains)
    if keys and main in pb.codes:
        given = [k.get(uid) for k in keys]
        voted.key, voted.value = vote_key(given)
        voted.key_votes = [g[0] if g else "" for g in given]
    if mentions and main != NOTHING:
        voted.mentions = vote_mentions([m.get(uid) for m in mentions])
    return voted


def vote(passes: Sequence[Mapping[str, Label]], units: Sequence[str], pb: Playbook, *,
         keys: Sequence[Mapping[str, KeyValue]] | None = None,
         mentions: Sequence[Mapping[str, Names]] | None = None) -> dict[str, Voted]:
    """Majority per unit on the main label. `keys` holds each pass's (key, value) per unit; only a coded unit
    keeps one (vote_key). `mentions` holds each pass's names per unit; every unit but one that states no point keeps
    the names most passes gave it (vote_mentions)."""
    return {u: _vote_unit([p.get(u) for p in passes], u, pb, keys=keys, mentions=mentions) for u in units}
