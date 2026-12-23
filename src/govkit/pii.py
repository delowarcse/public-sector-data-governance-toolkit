"""Find personal information in a table: whole columns of it, and items inside free text.

The scanner works in two passes.

1. Each column is classified from its header and its values. A column named
   `guardian_phone` whose values look like phone numbers is a phone column;
   so is an unnamed column where most values are phone numbers. Columns named
   for gender, health, ethnicity and the like are flagged from the header
   alone, since their values (F, M, X) carry no pattern.
2. Every other column is read as free text, cell by cell, with patterns for
   each kind of personal information plus the context that makes a bare
   number personal: nine digits are a health number after "PHN", and a
   social insurance number after "SIN", but nothing on their own.

Everything runs locally with regular expressions and a list of first names
built from Alberta's baby names data. Reports show masked values only.

Known limits: names typed in capitals or lower case inside free text are
missed unless they follow a cue such as "spoke with" or "mother"; surnames
alone are found only after a title (Mr., Ms., Dr.); street addresses must
start with a number.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import OrderedDict
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from importlib import resources
from pathlib import Path

import pandas as pd

# type: (category, plain description)
TYPES = {
    "PERSON_NAME": ("direct", "a person's name"),
    "EMAIL": ("direct", "an e-mail address"),
    "PHONE": ("direct", "a phone number"),
    "HEALTH_NUMBER": ("direct", "an Alberta personal health number"),
    "SIN": ("direct", "a social insurance number"),
    "STREET_ADDRESS": ("direct", "a street address"),
    "IDENTIFIER": ("direct", "a number that identifies a person, such as a student number"),
    "POSTAL_CODE": ("quasi", "a postal code"),
    "DATE_OF_BIRTH": ("quasi", "a date of birth"),
    "GENDER": ("quasi", "gender or sex"),
    "SENSITIVE": ("sensitive", "health, disability, ethnicity, religion or similar"),
}
CATEGORY_RANK = {"direct": 3, "sensitive": 2, "quasi": 1}
# When two patterns claim the same text, the more specific one wins.
PRIORITY = [
    "EMAIL", "STREET_ADDRESS", "SIN", "HEALTH_NUMBER", "PHONE", "POSTAL_CODE",
    "DATE_OF_BIRTH", "PERSON_NAME",
]  # fmt: skip
ALBERTA_AREA_CODES = {"403", "587", "780", "825", "368"}


@lru_cache(maxsize=1)
def given_names() -> frozenset[str]:
    text = resources.files("govkit").joinpath("data/given_names.txt").read_text(encoding="utf-8")
    return frozenset(line for line in text.splitlines() if line and not line.startswith("#"))


# --------------------------------------------------------------------------
# Patterns for free text
# --------------------------------------------------------------------------

EMAIL_RE = re.compile(r"(?<![\w.+-])[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
PHONE_RE = re.compile(
    r"(?<![\w+])(?P<country>\+?1[\s.-]?)?(?:\((?P<area1>[2-9]\d{2})\)\s?|(?P<area2>[2-9]\d{2})"
    r"(?P<sep1>[\s.-]?))(?P<exchange>[2-9]\d{2})(?P<sep2>[\s.-]?)\d{4}(?![\d-])"
)
POSTAL_RE = re.compile(
    r"(?<![A-Za-z0-9])[ABCEGHJ-NPRSTVXY]\d[ABCEGHJ-NPRSTV-Z][ -]?\d[ABCEGHJ-NPRSTV-Z]\d"
    r"(?![A-Za-z0-9])",
    re.IGNORECASE,
)
HEALTH_HYPHEN_RE = re.compile(r"(?<![\d-])\d{5}-\d{4}(?![\d-])")
NINE_DIGITS_RE = re.compile(r"(?<![\d-])\d{9}(?![\d-])")
SIN_GROUPED_RE = re.compile(r"(?<![\d-])\d{3}([ -])\d{3}\1\d{3}(?![\d-])")
HEALTH_CONTEXT_RE = re.compile(
    r"\b(?:PHN|ULI|AHCIP|personal health (?:number|no\.?)"
    r"|health ?(?:care|card)? (?:number|no\.?|#))\W{0,4}$",
    re.IGNORECASE,
)
SIN_CONTEXT_RE = re.compile(r"\b(?:SIN|social insurance (?:number|no\.?|#))\W{0,4}$", re.IGNORECASE)
MONTHS = (
    "January|February|March|April|May|June|July|August|September|October|November|December|"
    "Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec"
)
DATE_RE = re.compile(
    rf"\b(?:\d{{4}}-\d{{1,2}}-\d{{1,2}}|\d{{1,2}}/\d{{1,2}}/\d{{4}}"
    rf"|(?:{MONTHS})\.? \d{{1,2}},? \d{{4}}|\d{{1,2}} (?:{MONTHS})\.? \d{{4}})\b"
)
DOB_CONTEXT_RE = re.compile(
    r"\b(?:DOB|D\.O\.B\.?|date of birth|birth ?date|birthday|born(?: on)?)\b[^.;\n]{0,25}$",
    re.IGNORECASE,
)
STREET_TYPES = (
    "Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Boulevard|Blvd|Crescent|Cres|Close|Way|Court|Ct|"
    "Place|Pl|Lane|Ln|Trail|Trl|Gate|Heights|Hts|Green|Grove|Terrace|Mews|Circle|Cir|Point|"
    "Rise|View|Landing|Bay|Square|Sq|Highway|Hwy"
)
ADDRESS_RE = re.compile(
    rf"(?<![\w-])\d{{1,6}}[A-Za-z]?(?:\s*-\s*|\s+)(?:\d{{1,3}}(?:st|nd|rd|th)?\s+|[A-Za-z'.]+\s+){{1,3}}"
    rf"(?:{STREET_TYPES})\b\.?(?:\s+(?:NW|NE|SW|SE))?(?![\w])",
    re.IGNORECASE,
)
TITLE_RE = re.compile(r"\b(?:Mr|Mrs|Ms|Miss|Mx|Dr)\.?\s+[A-Z][A-Za-z'-]+(?:\s+[A-Z][A-Za-z'-]+)?")
NAME_TOKEN = r"[A-Z][a-z]+(?:[-'][A-Z]?[a-z]+)?"
CUE_RE = re.compile(
    # The verbs match in any case; family words only in lower case, because
    # capitalized "Father" or "Mother" before a name is usually a religious
    # title ("Father Lacombe School"), not a relative in a case note.
    r"(?:(?i:\b(?:met with|spoke with|spoke to|talked (?:to|with)|called|e-?mailed"
    r"|left a message for|message from|call from|visit from|referred by))"
    r"|\b(?:mother|father|mom|dad|guardian|grandmother|grandfather|grandma|grandpa|aunt|uncle"
    rf"|stepmother|stepfather|foster parent|caregiver|parent))\b,?\s+(?P<name>{NAME_TOKEN}"
    rf"(?:\s+{NAME_TOKEN})?)"
)
# A lookahead, so a pair is tried at every word: in "Met Jane Smith" the pair
# "Met Jane" is rejected, and "Jane Smith" must still get its turn.
FULL_NAME_RE = re.compile(rf"\b(?=(?P<given>{NAME_TOKEN})\s+(?P<surname>{NAME_TOKEN})\b)")
# Capitalized words that follow a first name in the names of organizations
# and places, not people: "Grace Lutheran School", "Victoria Park".
ORG_WORDS = frozenset(
    """
    school schools academy college collegiate university institute centre center program
    programs services service society association foundation conference club church parish
    chapel catholic roman lutheran christian baptist anglican mennonite adventist evangelical
    united islamic jewish hebrew public separate charter elementary junior senior high middle
    secondary primary academic classical community memorial rural regional day home homes care
    daycare childcare preschool playschool kindergarten learning early education family families
    team office department hospital clinic library arena ltd inc corp limited campus site
    location colony hutterite camp fellowship guild outreach intermediate central house mission
    """.split()
)
# French articles are in the birth records as first names, but in Alberta's
# place and school names ("Lac La Biche", "Ecole Le Ruisseau") they are articles.
NOT_GIVEN = frozenset({"la", "le"})
PLACE_WORDS = frozenset(
    """
    hall park lake creek river valley hill hills ridge station north south east west upper lower
    county city town village district region division alberta calgary edmonton canada monday
    tuesday wednesday thursday friday saturday sunday january february march april may june july
    august september october november december
    """.split()
) | frozenset(STREET_TYPES.lower().split("|"))
NOT_SURNAMES = ORG_WORDS | PLACE_WORDS
PERSON_CUE_GROUP = "name"


@dataclass
class Match:
    pii_type: str
    start: int
    end: int
    value: str
    detector: str


def _is_luhn(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 1:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def _phone_ok(m: re.Match, text: str) -> bool:
    area = m.group("area1") or m.group("area2")
    has_format = bool(m.group("country") or m.group("area1") or m.group("sep1") or m.group("sep2"))
    if has_format:
        return True
    # Ten bare digits are a phone number only with an Alberta area code or a cue nearby.
    before = text[max(0, m.start() - 20) : m.start()].lower()
    return area in ALBERTA_AREA_CODES or any(w in before for w in ("phone", "tel", "call", "cell"))


def find_in_text(text: str) -> list[Match]:
    """Every item of personal information in one piece of text, overlaps resolved."""
    if not isinstance(text, str) or not text.strip():
        return []
    found: list[Match] = []
    for m in EMAIL_RE.finditer(text):
        found.append(Match("EMAIL", m.start(), m.end(), m.group(), "email pattern"))
    for m in ADDRESS_RE.finditer(text):
        found.append(Match("STREET_ADDRESS", m.start(), m.end(), m.group(), "street address"))
    for m in SIN_GROUPED_RE.finditer(text):
        if _is_luhn(re.sub(r"\D", "", m.group())):
            found.append(Match("SIN", m.start(), m.end(), m.group(), "SIN pattern and check digit"))
    for m in HEALTH_HYPHEN_RE.finditer(text):
        found.append(Match("HEALTH_NUMBER", m.start(), m.end(), m.group(), "health number format"))
    for m in NINE_DIGITS_RE.finditer(text):
        before = text[max(0, m.start() - 40) : m.start()]
        if HEALTH_CONTEXT_RE.search(before):
            found.append(
                Match("HEALTH_NUMBER", m.start(), m.end(), m.group(), "nine digits after PHN")
            )
        elif SIN_CONTEXT_RE.search(before) and _is_luhn(m.group()):
            found.append(Match("SIN", m.start(), m.end(), m.group(), "nine digits after SIN"))
    for m in PHONE_RE.finditer(text):
        if _phone_ok(m, text):
            found.append(Match("PHONE", m.start(), m.end(), m.group(), "phone pattern"))
    for m in POSTAL_RE.finditer(text):
        found.append(Match("POSTAL_CODE", m.start(), m.end(), m.group(), "postal code pattern"))
    for m in DATE_RE.finditer(text):
        if DOB_CONTEXT_RE.search(text[max(0, m.start() - 45) : m.start()]):
            found.append(Match("DATE_OF_BIRTH", m.start(), m.end(), m.group(), "date after DOB"))
    found += _names(text)
    return _span_values(text, _resolve(found))


def _next_word(text: str, end: int) -> str:
    m = re.match(r"\s+([A-Za-z]+)", text[end:])
    return m.group(1).lower() if m else ""


def _org_follows(text: str, end: int, limit: int = 3) -> bool:
    """Whether the capitalized words right after a match include an organization word."""
    rest = text[end:]
    for _ in range(limit):
        m = re.match(r"\s+([A-Z][A-Za-z'.-]*)", rest)
        if not m:
            return False
        if m.group(1).lower().strip(".'") in ORG_WORDS:
            return True
        rest = rest[m.end() :]
    return False


def _names(text: str) -> list[Match]:
    """Names of people. Without a cue, a name before "School" or "Ltd" names an organization."""
    names = given_names()
    out = []
    for m in TITLE_RE.finditer(text):
        # "Mrs. Hall" is a person; "Dr. Oakley School" is a school.
        words = m.group().split()[1:]
        if not any(w.lower() in ORG_WORDS for w in words) and (
            _next_word(text, m.end()) not in ORG_WORDS
        ):
            out.append(Match("PERSON_NAME", m.start(), m.end(), m.group(), "title and name"))
    for m in CUE_RE.finditer(text):
        # After "met with" or "mother", capitalized words are most likely a
        # name, even a surname such as Hall; "met with Learning Support" is not.
        words = m.group(PERSON_CUE_GROUP).split()
        if words[0].lower() in NOT_SURNAMES:
            continue
        if len(words) > 1 and words[1].lower() in ORG_WORDS:
            words = words[:1]
        s = m.start(PERSON_CUE_GROUP)
        value = " ".join(words)
        out.append(Match("PERSON_NAME", s, s + len(value), value, "name after a cue"))
    for m in FULL_NAME_RE.finditer(text):
        given, surname = m.group("given"), m.group("surname")
        start, end = m.start("given"), m.end("surname")
        if (
            given.lower() in names
            and given.lower() not in NOT_GIVEN
            and surname.lower() not in NOT_SURNAMES
            and _next_word(text, end) not in NOT_SURNAMES
            and not _org_follows(text, end)
        ):
            out.append(Match("PERSON_NAME", start, end, text[start:end], "first name and surname"))
    return out


def _resolve(found: list[Match]) -> list[Match]:
    """Merge overlapping matches of one type; between types, keep the more specific."""
    rank = {t: i for i, t in enumerate(PRIORITY)}
    found.sort(key=lambda x: (rank[x.pii_type], x.start, -(x.end - x.start)))
    kept: list[Match] = []
    for cand in found:
        clash = None
        for k in kept:
            if cand.start < k.end and k.start < cand.end:
                clash = k
                break
        if clash is None:
            kept.append(cand)
        elif clash.pii_type == cand.pii_type and (cand.start < clash.start or cand.end > clash.end):
            clash.start, clash.end = min(clash.start, cand.start), max(clash.end, cand.end)
    kept.sort(key=lambda x: x.start)
    return kept


def _span_values(text: str, matches: list[Match]) -> list[Match]:
    """Merging can widen a match, so its value is read back from the text."""
    for m in matches:
        m.value = text[m.start : m.end]
    return matches


# --------------------------------------------------------------------------
# Columns
# --------------------------------------------------------------------------

PERSON_WORDS = {
    "student", "guardian", "parent", "contact", "client", "patient", "person", "child", "mother",
    "father", "staff", "employee", "teacher", "worker", "applicant", "resident", "member",
    "caller", "recipient", "customer", "user", "participant", "learner", "caregiver",
}  # fmt: skip
ENTITY_WORDS = {
    "school", "program", "authority", "organization", "organisation", "org", "company",
    "business", "agency", "facility", "file", "product", "service", "street", "city",
    "community", "project", "dataset", "table", "field", "column", "site", "centre", "center",
    "provider", "operator", "municipality", "region", "division", "district", "course",
}  # fmt: skip
NAME_PARTS = {"first", "given", "fore", "last", "sur", "family", "full", "middle", "maiden",
              "nick", "preferred", "legal"}  # fmt: skip
SENSITIVE_WORDS = {
    "disability", "diagnosis", "medical", "medication", "condition", "ethnicity", "ethnic",
    "race", "religion", "religious", "indigenous", "aboriginal", "sexual", "orientation",
    "income", "criminal", "immigration", "citizenship", "health",
}  # fmt: skip


def header_tokens(header: str) -> list[str]:
    """`guardianPhone`, `Guardian Phone` and `guardian_phone` all give ['guardian', 'phone']."""
    return [t.lower() for t in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", str(header))]


def header_type(header: str) -> str | None:
    """The kind of personal information a column name suggests, if any."""
    t = set(header_tokens(header))
    joined = "".join(header_tokens(header))
    if "email" in t or ("e" in t and "mail" in t):
        return "EMAIL"
    if t & {"phone", "telephone", "tel", "cell", "mobile", "fax"}:
        return "PHONE"
    if t & {"postal", "postcode", "zip"} or {"post", "code"} <= t:
        return "POSTAL_CODE"
    if t & {"dob", "birth", "birthdate", "birthday", "born"}:
        return "DATE_OF_BIRTH"
    if t & {"phn", "ahcip", "uli"} or ("health" in t and t & {"number", "no", "num", "card", "id"}):
        return "HEALTH_NUMBER"
    if "sin" in t or {"social", "insurance"} <= t:
        return "SIN"
    if t & {"address", "addr", "street"} and not t & {"email", "ip", "web", "mac", "url"}:
        return "STREET_ADDRESS"
    if t & {"surname", "firstname", "lastname", "forename", "fname", "lname"} or (
        "name" in t and (t & NAME_PARTS or t & PERSON_WORDS) and not t & ENTITY_WORDS
    ):
        return "PERSON_NAME"
    if t & {"gender", "sex"}:
        return "GENDER"
    if "asn" in t or (t & PERSON_WORDS and t & {"id", "number", "no", "num", "identifier"}):
        return "IDENTIFIER"
    if t & SENSITIVE_WORDS or "specialneeds" in joined:
        return "SENSITIVE"
    return None


def _looks_like_name(value: str, surname_column: bool) -> bool:
    names = given_names()
    v = value.strip()
    if "," in v:  # "SMITH, Jane"
        last, _, first = v.partition(",")
        return bool(first.strip()) and first.split()[0].lower() in names and last.strip() != ""
    words = v.split()
    if not words or not all(re.fullmatch(r"[A-Za-z][A-Za-z'.-]*", w) for w in words):
        return False
    if surname_column:
        return len(words) <= 3
    return words[0].lower() in names and len(words) <= 4


def value_share(values: pd.Series, pii_type: str, header: str | None = None) -> float:
    """The share of values that are, as a whole, the given kind of personal information."""
    if values.empty:
        return 0.0
    hint = header_type(header) if header else None
    tokens = set(header_tokens(header)) if header else set()
    surname_col = hint == "PERSON_NAME" and bool(tokens & {"last", "sur", "surname", "family",
                                                           "lastname", "lname"})  # fmt: skip

    def one(v: str) -> bool:
        v = v.strip()
        if pii_type == "EMAIL":
            return EMAIL_RE.fullmatch(v) is not None
        if pii_type == "PHONE":
            m = PHONE_RE.fullmatch(v)
            return bool(m) and (_phone_ok(m, v) or hint == "PHONE")
        if pii_type == "POSTAL_CODE":
            return POSTAL_RE.fullmatch(v) is not None
        if pii_type == "HEALTH_NUMBER":
            return bool(HEALTH_HYPHEN_RE.fullmatch(v)) or (
                hint == "HEALTH_NUMBER" and NINE_DIGITS_RE.fullmatch(v) is not None
            )
        if pii_type == "SIN":
            digits = re.sub(r"[ -]", "", v)
            grouped = SIN_GROUPED_RE.fullmatch(v) is not None
            return (
                (grouped or hint == "SIN")
                and digits.isdigit()
                and len(digits) == 9
                and (_is_luhn(digits))
            )
        if pii_type == "STREET_ADDRESS":
            m = ADDRESS_RE.match(v)
            return m is not None and m.end() >= len(v) * 0.6
        if pii_type == "DATE_OF_BIRTH":
            return DATE_RE.fullmatch(v) is not None
        if pii_type == "PERSON_NAME":
            return _looks_like_name(v, surname_col)
        return False

    distinct = values.value_counts()
    if len(distinct) > 3000:  # a sample of distinct values is plenty to judge a column
        distinct = distinct.sample(3000, random_state=0)
    hits = sum(int(n) for v, n in distinct.items() if one(str(v)))
    return hits / int(distinct.sum())


@dataclass
class ColumnResult:
    column: str
    pii_type: str | None
    category: str | None
    evidence: str
    match_share: float
    cells: int
    examples: list[str] = field(default_factory=list)


@dataclass
class TextFinding:
    row: int
    column: str
    pii_type: str
    start: int
    end: int
    masked: str
    detector: str


def classify_column(name: str, values: pd.Series) -> ColumnResult:
    values = values.dropna().astype(str)
    values = values[values.str.strip() != ""]
    hint = header_type(name)
    shares = {t: value_share(values, t, name) for t in PRIORITY} if len(values) else {}
    # Any column of dates would look like dates of birth, so that type needs the column name.
    by_values = {t: v for t, v in shares.items() if t != "DATE_OF_BIRTH"}
    best = max(by_values, key=by_values.get) if by_values else None
    best_share = by_values.get(best, 0.0) if best else 0.0
    chosen, evidence, share = None, "", 0.0
    if hint in shares:
        share = shares[hint]
        if share >= 0.3:
            chosen, evidence = hint, "column name and values"
        elif best_share >= 0.6:
            chosen, evidence, share = best, "values", best_share
        else:
            chosen, evidence = hint, "column name only"
    elif hint:
        chosen, evidence = hint, "column name"
    elif best and best_share >= (0.8 if best == "PERSON_NAME" else 0.6):
        chosen, evidence, share = best, "values", best_share
    category = TYPES[chosen][0] if chosen else None
    examples = [mask(v, chosen) for v in values.drop_duplicates().head(3)] if chosen else []
    return ColumnResult(name, chosen, category, evidence, round(share, 4), len(values), examples)


# --------------------------------------------------------------------------
# Masking
# --------------------------------------------------------------------------


def mask(value: str, pii_type: str | None) -> str:
    """A form of the value that shows its shape but not its content."""
    v = str(value)
    if pii_type == "EMAIL" and "@" in v:
        user, _, domain = v.partition("@")
        parts = domain.split(".")
        return f"{user[:1]}***@{parts[0][:1]}***." + ".".join(parts[1:])
    if pii_type in ("PHONE", "HEALTH_NUMBER", "SIN", "IDENTIFIER"):
        n_digits = sum(c.isdigit() for c in v)
        seen = 0
        out = []
        for c in v:
            if c.isdigit():
                seen += 1
                out.append(c if seen > n_digits - 2 else "*")
            else:
                out.append(c)
        return "".join(out)
    if pii_type == "POSTAL_CODE":
        return v[:3] + " ***"
    return re.sub(r"(?<=\w)\w", "*", v)


# --------------------------------------------------------------------------
# Scanning a table
# --------------------------------------------------------------------------


@dataclass
class ScanResult:
    label: str
    rows: int
    columns: list[ColumnResult]
    findings: list[TextFinding]
    allowed: list[str] = field(default_factory=list)

    @property
    def cells(self) -> int:
        return sum(c.cells for c in self.columns)

    def flagged_cells(self) -> int:
        in_columns = sum(
            c.cells for c in self.columns if c.pii_type and c.column not in self.allowed
        )
        in_text = len({(f.row, f.column) for f in self.findings if f.column not in self.allowed})
        return in_columns + in_text

    def worst(self) -> str | None:
        cats = [c.category for c in self.columns if c.category and c.column not in self.allowed]
        cats += [TYPES[f.pii_type][0] for f in self.findings if f.column not in self.allowed]
        return max(cats, key=CATEGORY_RANK.get) if cats else None

    def summary(self) -> dict:
        by_type: dict[str, int] = {}
        for f in self.findings:
            if f.column not in self.allowed:
                by_type[f.pii_type] = by_type.get(f.pii_type, 0) + 1
        cols = [c for c in self.columns if c.pii_type and c.column not in self.allowed]
        text_cols = sorted({f.column for f in self.findings if f.column not in self.allowed})
        flagged = self.flagged_cells()
        return {
            "table": self.label,
            "rows": self.rows,
            "columns": len(self.columns),
            "cells": self.cells,
            "columns_with_personal_information": len(cols),
            "columns_with_items_in_text": len(text_cols),
            "flagged_cells": flagged,
            "flagged_share": round(flagged / self.cells, 6) if self.cells else 0.0,
            "items_in_text_by_type": by_type,
            "worst_category": self.worst(),
            "allowed_columns": self.allowed,
        }


# A run checks one table several ways (metadata, dictionary, scan report,
# minimization review), and each needs the scan, the slowest step. Results
# depend only on the table's content, so they are kept by a fingerprint of it.
_SCANS: OrderedDict[str, tuple[list[ColumnResult], list[TextFinding]]] = OrderedDict()
_SCANS_KEPT = 8


def _fingerprint(df: pd.DataFrame) -> str | None:
    try:
        rows = pd.util.hash_pandas_object(df, index=True)
    except TypeError:  # pragma: no cover - values pandas cannot hash
        return None
    h = hashlib.sha256(rows.to_numpy().tobytes())
    # Hashing turns a missing value into text, so the missing cells go in separately.
    h.update(df.isna().to_numpy().tobytes())
    h.update(repr([str(c) for c in df.columns]).encode("utf-8"))
    return h.hexdigest()


def clear_cache() -> None:
    """Forget earlier scans, so the next scan reads every table again (for timing them)."""
    _SCANS.clear()


def scan_frame(
    df: pd.DataFrame, label: str = "table", allow: list[str] | None = None
) -> ScanResult:
    """Classify every column, then read the unclassified ones as free text."""
    key = _fingerprint(df)
    if key is not None and key in _SCANS:
        _SCANS.move_to_end(key)
        columns, findings = _SCANS[key]
    else:
        columns, findings = _scan(df)
        if key is not None:
            _SCANS[key] = (columns, findings)
            if len(_SCANS) > _SCANS_KEPT:
                _SCANS.popitem(last=False)
    return ScanResult(label, len(df), list(columns), list(findings), list(allow or []))


def _scan(df: pd.DataFrame) -> tuple[list[ColumnResult], list[TextFinding]]:
    columns: list[ColumnResult] = []
    findings: list[TextFinding] = []
    for col in df.columns:
        result = classify_column(col, df[col])
        columns.append(result)
        if result.pii_type is not None:
            continue
        values = df[col].dropna().astype(str)
        # Reading each distinct value once keeps repeated values (a program's
        # address on every inspection row) from costing a regex pass each.
        cache: dict[str, list[Match]] = {}
        for row, text in values.items():
            if text not in cache:
                cache[text] = [] if (text.isdigit() and len(text) < 9) else find_in_text(text)
            for m in cache[text]:
                findings.append(
                    TextFinding(int(df.index.get_loc(row)), col, m.pii_type, m.start, m.end,
                                mask(m.value, m.pii_type), m.detector)
                )  # fmt: skip
    return columns, findings


# --------------------------------------------------------------------------
# Scoring against planted truth
# --------------------------------------------------------------------------


def evaluate(result: ScanResult, truth_text: pd.DataFrame, truth_columns: dict[str, str]) -> dict:
    """Recall and precision of a scan against the items a generator planted.

    `truth_text` has one row per planted item in free text (row, column,
    pii_type, start, end); `truth_columns` maps each column that is wholly
    personal information to its type.
    """
    by_col = {c.column: c for c in result.columns}
    col_rows = []
    for col, expected in truth_columns.items():
        got = by_col.get(col)
        ok = got is not None and got.pii_type == expected
        col_rows.append({"column": col, "expected": expected,
                         "found": got.pii_type if got else None, "ok": ok,
                         "cells": got.cells if got else 0})  # fmt: skip
    extra_cols = [c.column for c in result.columns if c.pii_type and c.column not in truth_columns]

    found_idx: set[int] = set()
    per_type: dict[str, dict[str, int]] = {}
    index: dict[tuple[int, str], list[tuple[int, TextFinding]]] = {}
    for i, f in enumerate(result.findings):
        index.setdefault((f.row, f.column), []).append((i, f))
    for t in truth_text.itertuples(index=False):
        stats = per_type.setdefault(t.pii_type, {"planted": 0, "found": 0})
        stats["planted"] += 1
        hit = False
        for i, f in index.get((int(t.row), t.column), []):
            if f.pii_type == t.pii_type and f.start < int(t.end) and int(t.start) < f.end:
                found_idx.add(i)
                hit = True
        stats["found"] += int(hit)
    text_cols = set(truth_text["column"]) if len(truth_text) else set()
    in_text = [i for i, f in enumerate(result.findings) if f.column in text_cols]
    false_pos = [result.findings[i] for i in in_text if i not in found_idx]
    planted = sum(s["planted"] for s in per_type.values())
    found = sum(s["found"] for s in per_type.values())
    return {
        "columns": col_rows,
        "columns_found": sum(r["ok"] for r in col_rows),
        "columns_planted": len(col_rows),
        "cells_found": sum(r["cells"] for r in col_rows if r["ok"]),
        "extra_columns_flagged": extra_cols,
        "text_by_type": per_type,
        "text_planted": planted,
        "text_found": found,
        "text_recall": round(found / planted, 4) if planted else None,
        "text_findings": len(in_text),
        "text_false_positives": len(false_pos),
        "text_precision": round((len(in_text) - len(false_pos)) / len(in_text), 4)
        if in_text
        else None,
        "false_positive_examples": [asdict(f) for f in false_pos[:20]],
    }


# --------------------------------------------------------------------------
# Reports
# --------------------------------------------------------------------------


def to_dict(result: ScanResult) -> dict:
    return {
        "summary": result.summary(),
        "columns": [asdict(c) for c in result.columns],
        "items_in_text": _text_table(result),
    }


def _text_table(result: ScanResult) -> list[dict]:
    """Items found in free text, grouped by column and type, with masked examples."""
    groups: dict[tuple[str, str], dict] = {}
    for f in result.findings:
        empty = {"column": f.column, "pii_type": f.pii_type, "items": 0, "rows": set(),
                 "examples": []}  # fmt: skip
        g = groups.setdefault((f.column, f.pii_type), empty)
        g["items"] += 1
        g["rows"].add(f.row)
        if len(g["examples"]) < 3 and f.masked not in g["examples"]:
            g["examples"].append(f.masked)
    out = []
    for g in groups.values():
        g["rows"] = len(g["rows"])
        out.append(g)
    return sorted(out, key=lambda g: (-g["items"], g["column"]))


def markdown(result: ScanResult, evaluation: dict | None = None) -> str:
    s = result.summary()
    lines = [
        f"# Personal information scan: {result.label}",
        "",
        f"{s['rows']:,} rows and {s['columns']} columns ({s['cells']:,} filled cells) were scanned "
        "on this computer; nothing was sent anywhere. Values below are masked.",
        "",
        f"**Flagged cells:** {s['flagged_cells']:,} of {s['cells']:,} "
        f"({s['flagged_share'] * 100:.2f}%).",
        "",
        "## Columns that hold personal information",
        "",
    ]
    cols = [c for c in result.columns if c.pii_type]
    if cols:
        lines += ["| Column | Holds | Kind | How it was recognized | Share matching | Examples |",
                  "|---|---|---|---|---|---|"]  # fmt: skip
        for c in cols:
            allowed = " (reviewed: not personal)" if c.column in result.allowed else ""
            lines.append(
                f"| {c.column}{allowed} | {TYPES[c.pii_type][1]} | {c.category} | {c.evidence} | "
                f"{c.match_share * 100:.0f}% | {', '.join(c.examples)} |"
            )
    else:
        lines.append("None.")
    lines += ["", "## Personal information inside other columns", ""]
    groups = _text_table(result)
    if groups:
        lines += ["| Column | Holds | Items | Rows | Examples |", "|---|---|---|---|---|"]
        for g in groups:
            lines.append(f"| {g['column']} | {TYPES[g['pii_type']][1]} | {g['items']:,} | "
                         f"{g['rows']:,} | {', '.join(g['examples'])} |")  # fmt: skip
    else:
        lines.append("None.")
    if evaluation:
        e = evaluation
        lines += [
            "",
            "## Against the planted truth",
            "",
            f"- Columns of personal information recognized: {e['columns_found']} of "
            f"{e['columns_planted']}.",
            f"- Items planted in free text and found: {e['text_found']:,} of "
            f"{e['text_planted']:,} (recall {e['text_recall'] * 100:.1f}%).",
            f"- Items flagged in free text that were not planted: {e['text_false_positives']:,} "
            f"of {e['text_findings']:,} flagged (precision {e['text_precision'] * 100:.1f}%).",
            "",
            "| Type | Planted | Found |",
            "|---|---|---|",
        ]
        for t, st in sorted(e["text_by_type"].items()):
            lines.append(f"| {t} | {st['planted']:,} | {st['found']:,} |")
    return "\n".join(lines) + "\n"


def write_report(result: ScanResult, out_dir: str | Path, evaluation: dict | None = None
                 ) -> list[Path]:  # fmt: skip
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", Path(result.label).stem)
    data = to_dict(result)
    if evaluation:
        data["evaluation"] = evaluation
    j = out_dir / f"{stem}.pii.json"
    j.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    m = out_dir / f"{stem}.pii.md"
    m.write_text(markdown(result, evaluation), encoding="utf-8", newline="\n")
    c = out_dir / f"{stem}.pii_findings.csv"
    findings = pd.DataFrame([asdict(f) for f in result.findings],
                            columns=["row", "column", "pii_type", "start", "end", "masked",
                                     "detector"])  # fmt: skip
    # People count rows from 1, the first row after the header; code counts from 0.
    findings["row"] = findings["row"] + 1
    findings.to_csv(c, index=False, lineterminator="\n")
    return [j, m, c]
