"""A synthetic student services dataset with personal information planted in known places.

Everything is invented by a seeded random generator, so the same seed always
gives the same file. The people are random combinations of common first names
and surnames; the schools are numbered, not named; addresses, dates and notes
are made up. Phone numbers use the 555-0100 to 555-0199 range set aside for
fiction, e-mail addresses use the domains reserved for examples (RFC 2606),
and health and social insurance numbers are random digits. Social insurance
numbers pass the same check-digit test real ones do and start with 0, like
the fictitious example 046 454 286; any match with a real number is chance.

Twelve columns hold personal information, and the free-text case notes carry
more of it, written the way staff write notes: "Spoke with her mother, Jane",
"call back at (403) 555-0142", "PHN 12345-6789". The notes also carry text
that looks like personal information but is not (room numbers, form numbers,
times, "Summer Program"). The truth file records where every planted item
sits, so the PII scanner's recall and precision can be measured exactly.

Last, a few dozen quality problems of the usual kinds are planted in known
rows (blank and mistyped postal codes, a repeated record number, services
that end before they start, a birth year typed fifty years out), so the
quality rules can be scored the same way.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from govkit.io import write_table

SEED = 2026
ROWS = 2500
EXTRACT_DATE = dt.date(2026, 11, 30)
DEFECTS = {
    "postal_code_missing": 30,
    "postal_code_malformed": 12,
    "record_id_repeated": 6,
    "service_end_before_start": 10,
    "closed_without_end": 7,
    "birth_date_in_future": 5,
    "service_type_capitalization": 9,
}

GIVEN_F = (
    "Olivia Emma Ava Sophia Charlotte Amelia Chloe Emily Hannah Abigail Ella Lily Zoe Sarah "
    "Jessica Megan Rachel Laura Nicole Ashley Jennifer Amanda Michelle Stephanie Melissa "
    "Priya Aisha Fatima Mei Hana Maria Sofia Isabella Gabrielle Camille Leah Nadia Noor Anika "
    "Jasmine Simran Harleen Kaitlyn Brooke Paige Jade Erin Tessa Ruby Holly Natalie"
).split()
GIVEN_M = (
    "Liam Noah Oliver Benjamin Lucas Ethan Jacob Logan Owen Nathan Ryan Michael David Daniel "
    "Matthew Andrew Christopher Joshua Tyler Kevin Justin Brandon Jason Eric Adam Omar Ali "
    "Ahmed Yusuf Arjun Rohan Gurpreet Harjot Wei Jun Hiroshi Mateo Diego Gabriel Antoine "
    "Mathieu Kyle Cole Evan Isaac Caleb Jordan Aaron Marcus Victor Simon"
).split()
SURNAMES = (
    "Smith Brown Tremblay Martin Roy Wilson MacDonald Gagnon Johnson Taylor Campbell Anderson "
    "Leblanc Lee Wong Chen Liu Singh Gill Sandhu Dhillon Grewal Patel Shah Khan Ahmed Hussain "
    "Nguyen Tran Pham Santos Reyes Cruz Garcia Lopez Rodriguez Kowalski Kovalenko Shevchenko "
    "Schmidt Mueller Fischer Weber Wagner Becker Thompson White Harris Clark Lewis Walker Hall "
    "Young Allen King Wright Scott Green Baker Adams Nelson Carter Mitchell Roberts Turner "
    "Phillips Evans Edwards Collins Stewart Morris Murphy Cook Rogers Morgan Cooper Peterson "
    "Bailey Reed Kelly Howard Cox Ward Richardson Watson Brooks Wood James Bennett Gray Hughes "
    "Price Sanders Myers Long Ross Foster Jensen Larsen Olsen Hansen Nielsen Okafor Mensah "
    "Haddad Khoury Mansour Bouchard Gauthier Morin Lavoie Fortin Ouellet Pelletier Belanger"
).split()
STREETS = (
    "Aspen Birch Maple Cedar Willow Spruce Poplar Tamarack Larch Juniper Saskatoon Chinook "
    "Coulee Foothills Meadow Ridge Bluff Canyon"
).split()
STREET_TYPES = ("Street", "Avenue", "Road", "Drive", "Crescent", "Way", "Close", "Court", "Place")
QUADRANTS = ("NW", "NE", "SW", "SE", "")
# City, share of students and the first letters of its postal codes.
CITIES = (
    ("Calgary", 0.34, ("T2", "T3")),
    ("Edmonton", 0.28, ("T5", "T6")),
    ("Red Deer", 0.06, ("T4N", "T4P", "T4R")),
    ("Lethbridge", 0.05, ("T1H", "T1J", "T1K")),
    ("St. Albert", 0.04, ("T8N",)),
    ("Medicine Hat", 0.04, ("T1A", "T1B", "T1C")),
    ("Grande Prairie", 0.04, ("T8V", "T8W", "T8X")),
    ("Airdrie", 0.04, ("T4A", "T4B")),
    ("Spruce Grove", 0.03, ("T7X",)),
    ("Fort McMurray", 0.03, ("T9H", "T9J", "T9K")),
    ("Okotoks", 0.025, ("T1S",)),
    ("Camrose", 0.025, ("T4V",)),
)
POSTAL_LETTERS = "ABCEGHJKLMNPRSTVWXYZ"
SERVICES = (
    "Counselling", "Learning support", "Speech-language", "Attendance support",
    "Nutrition program", "Transportation", "Mental health referral", "English language learning",
)  # fmt: skip
SUPPORT = ("none", "learning", "communication", "behavioural", "physical", "medical")
SUPPORT_P = (0.6, 0.15, 0.08, 0.08, 0.04, 0.05)
RELATIONS = ("mother", "father", "guardian", "grandmother", "grandfather", "aunt", "uncle")
TITLES = ("Mr.", "Mrs.", "Ms.", "Dr.")

# Which columns hold personal information, and of what kind. The scanner is
# scored against this and against the notes' spans in the truth file.
PII_COLUMNS = {
    "student_id": "IDENTIFIER",
    "first_name": "PERSON_NAME",
    "last_name": "PERSON_NAME",
    "date_of_birth": "DATE_OF_BIRTH",
    "home_address": "STREET_ADDRESS",
    "postal_code": "POSTAL_CODE",
    "student_email": "EMAIL",
    "guardian_name": "PERSON_NAME",
    "guardian_phone": "PHONE",
    "guardian_email": "EMAIL",
    "health_number": "HEALTH_NUMBER",
    "gender": "GENDER",
}

# Text that resembles personal information but is not. Every note may carry
# one, and none of it should be flagged.
DISTRACTORS = (
    "Room 204 is booked for the next session.",
    "Bus 7 changes its route on 2026-03-02.",
    "Referral form RF-2026-118 was sent to the team.",
    "Math assessment score was 78 out of 100.",
    "Booked 10:30-11:15 on Tuesday.",
    "Grade 9 team meeting is on Thursday.",
    "Call the school office at extension 2214 for the schedule.",
    "File 2026-0012 opened for the request.",
    "Attended 3 of 4 sessions this term.",
    "The Summer Program starts in July.",
    "The Learning Support Team reviewed the plan.",
    "Follow up at the Red Deer office.",
    "Joined the Spring Break camp at School 04.",
    "Transit pass 4410 2231 issued for the term.",
    "Locker 1123 reassigned.",
    "Fee waiver of 250.00 approved.",
    "Will review progress in May.",
    "Lunch program forms are due by June 15.",
)
PLAIN = (
    "Attended counselling as planned; good progress.",
    "Reviewed the support plan with the classroom teacher.",
    "Waitlisted until a spot opens next month.",
    "Transportation request approved for the semester.",
    "Student reports feeling settled at the new school.",
    "Speech-language assessment completed; results to follow.",
    "No concerns raised at the check-in.",
    "Attendance has improved since the last review.",
)


@dataclass
class Note:
    """A case note under construction, recording where each planted item sits."""

    text: str = ""
    spans: list[tuple[str, int, int, str]] = field(default_factory=list)

    def add(self, piece: str) -> None:
        self.text += piece

    def plant(self, pii_type: str, value: str) -> None:
        start = len(self.text)
        self.text += value
        self.spans.append((pii_type, start, start + len(value), value))


def _luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 1:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


class Generator:
    def __init__(self, seed: int = SEED):
        self.rng = np.random.default_rng(seed)

    def pick(self, seq):
        return seq[int(self.rng.integers(len(seq)))]

    def digits(self, n: int) -> str:
        return "".join(str(int(d)) for d in self.rng.integers(0, 10, n))

    def phone(self) -> str:
        area = self.pick(("403", "587", "780", "825", "368"))
        line = f"01{self.digits(2)}"
        style = self.rng.random()
        if style < 0.35:
            return f"{area}-555-{line}"
        if style < 0.55:
            return f"({area}) 555-{line}"
        if style < 0.70:
            return f"{area}.555.{line}"
        if style < 0.85:
            return f"+1 {area} 555 {line}"
        return f"{area}555{line}"

    def postal(self, city_prefixes) -> str:
        prefix = self.pick(city_prefixes)
        while len(prefix) < 3:
            prefix += self.pick(POSTAL_LETTERS) if len(prefix) == 2 else str(self.rng.integers(10))
        code = f"{prefix} {self.rng.integers(10)}{self.pick(POSTAL_LETTERS)}{self.rng.integers(10)}"
        return code

    def health_number(self, hyphen: bool = True) -> str:
        d = self.digits(9)
        return f"{d[:5]}-{d[5:]}" if hyphen else d

    def sin(self) -> str:
        while True:
            d = "0" + self.digits(8)
            if _luhn_ok(d):
                return d

    def address(self) -> str:
        number = int(self.rng.integers(1, 9999))
        quadrant = self.pick(QUADRANTS)
        street = f"{number} {self.pick(STREETS)} {self.pick(STREET_TYPES)}"
        return f"{street} {quadrant}".strip()

    def email(self, given: str, surname: str, domain: str) -> str:
        style = self.rng.random()
        g, s = given.lower(), surname.lower()
        if style < 0.5:
            return f"{g}.{s}@{domain}"
        if style < 0.8:
            return f"{g[0]}{s}{self.rng.integers(10, 99)}@{domain}"
        return f"{given[0]}.{surname}@{domain}"


def _date_text(rng_pick, d: dt.date) -> str:
    style = rng_pick((0, 1, 2))
    if style == 0:
        return d.isoformat()
    if style == 1:
        return f"{d.strftime('%B')} {d.day}, {d.year}"
    return d.strftime("%d/%m/%Y")


def _note(g: Generator, row: dict) -> Note:
    """One to three sentences, some with planted personal information."""
    note = Note()
    kind = g.rng.random()
    guardian_given, guardian_surname = row["_guardian"]
    if kind < 0.12:
        note.add(f"Spoke with {row['_pronoun']} {row['guardian_relationship']}, ")
        note.plant("PERSON_NAME", guardian_given)
        note.add(", about attendance.")
    elif kind < 0.22:
        note.add("Met with ")
        note.plant("PERSON_NAME", f"{guardian_given} {guardian_surname}")
        note.add(" about the bus route; call back at ")
        note.plant("PHONE", g.phone())
        note.add(".")
    elif kind < 0.30:
        note.plant("PERSON_NAME", f"{g.pick(TITLES)} {g.pick(SURNAMES)}")
        note.add(" from the district office will join the next meeting.")
    elif kind < 0.37:
        note.add("Nursing referral needs the PHN ")
        note.plant("HEALTH_NUMBER", g.health_number(hyphen=g.rng.random() < 0.6))
        note.add(".")
    elif kind < 0.42:
        note.add("Forms sent to ")
        note.plant("EMAIL", g.email(guardian_given, guardian_surname, "example.com"))
        note.add(" for signature.")
    elif kind < 0.47:
        note.add("Family moved to ")
        note.plant("STREET_ADDRESS", g.address())
        note.add(", ")
        note.plant("POSTAL_CODE", g.postal(row["_prefixes"]).lower().replace(" ", "")
                   if g.rng.random() < 0.3 else g.postal(row["_prefixes"]))  # fmt: skip
        note.add("; update the bus stop.")
    elif kind < 0.51:
        note.add("Guardian gave a social insurance number by mistake (")
        sin = g.sin()
        sep = g.pick((" ", "-"))
        note.plant("SIN", f"{sin[:3]}{sep}{sin[3:6]}{sep}{sin[6:]}")
        note.add("); removed it from the form.")
    elif kind < 0.55:
        note.add("Date of birth on the referral is ")
        note.plant("DATE_OF_BIRTH", _date_text(g.pick, row["_dob"]))
        note.add(", please confirm.")
    elif kind < 0.60:
        note.add("Left a message for ")
        note.plant("PERSON_NAME", f"{g.pick(TITLES)} {guardian_surname}")
        note.add(" at ")
        note.plant("PHONE", g.phone())
        note.add(".")
    else:
        note.add(g.pick(PLAIN))
    if g.rng.random() < 0.45:
        note.add(" " + g.pick(DISTRACTORS))
    return note


def generate(rows: int = ROWS, seed: int = SEED) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The dataset and the truth for its notes: one row per planted item."""
    g = Generator(seed)
    city_names = [c[0] for c in CITIES]
    city_p = np.array([c[1] for c in CITIES])
    city_p = city_p / city_p.sum()
    today = EXTRACT_DATE
    student_ids = g.rng.choice(np.arange(100000, 1000000), size=rows, replace=False)
    records, truth = [], []
    for i in range(1, rows + 1):
        female = g.rng.random() < 0.49
        given = g.pick(GIVEN_F if female else GIVEN_M)
        surname = g.pick(SURNAMES)
        grade = int(g.rng.integers(0, 13))
        # Birthdays match the grade, give or take the usual year either way.
        dob = dt.date(2026 - 6 - grade + int(g.rng.integers(0, 2)), 1, 1) + dt.timedelta(
            days=int(g.rng.integers(0, 365))
        )
        city_i = int(g.rng.choice(len(CITIES), p=city_p))
        guardian = (
            g.pick(GIVEN_F + GIVEN_M),
            surname if g.rng.random() < 0.8 else g.pick(SURNAMES),
        )
        referral = today - dt.timedelta(days=int(g.rng.integers(10, 700)))
        status = g.pick(("active", "active", "closed", "waitlisted"))
        # Dates follow the status: a waitlisted service has not started, and a
        # closed one ended before the extract was taken.
        start = min(referral + dt.timedelta(days=int(g.rng.integers(0, 60))), today)
        end = start + dt.timedelta(days=int(g.rng.integers(20, 200)))
        if status == "closed" and end > today:
            status = "active"
        if status == "waitlisted":
            start = None
        if status != "closed":
            end = None
        row = {
            "record_id": f"SSR-{i:06d}",
            "student_id": f"STU-{student_ids[i - 1]}",
            "first_name": given,
            "last_name": surname,
            "date_of_birth": dob.isoformat(),
            "gender": ("F" if female else "M") if g.rng.random() < 0.97 else "X",
            "grade": "K" if grade == 0 else str(grade),
            "school": f"School {int(g.rng.integers(1, 13)):02d}",
            "home_address": g.address(),
            "city": city_names[city_i],
            "postal_code": g.postal(CITIES[city_i][2]),
            "student_email": g.email(given, surname, "students.example.org"),
            "guardian_name": f"{guardian[0]} {guardian[1]}"
            if g.rng.random() < 0.85
            else f"{guardian[1].upper()}, {guardian[0]}",
            "guardian_relationship": g.pick(RELATIONS),
            "guardian_phone": g.phone(),
            "guardian_email": g.email(guardian[0], guardian[1], "example.com"),
            "health_number": g.health_number(hyphen=g.rng.random() < 0.8),
            "service_type": g.pick(SERVICES),
            "referral_date": referral.isoformat(),
            "service_start": start.isoformat() if start else None,
            "service_end": end.isoformat() if end else None,
            "status": status,
            "support_category": str(g.rng.choice(SUPPORT, p=SUPPORT_P)),
            "consent_to_share": g.pick(("yes", "yes", "yes", "no")),
        }
        helpers = {
            "_guardian": guardian,
            "_dob": dob,
            "_prefixes": CITIES[city_i][2],
            "_pronoun": "her" if female else "his",
        }
        note = _note(g, {**row, **helpers})
        row["case_notes"] = note.text
        records.append(row)
        for pii_type, s, e, value in note.spans:
            truth.append(
                {"record_id": row["record_id"], "row": i - 1, "column": "case_notes",
                 "pii_type": pii_type, "start": s, "end": e, "value": value}
            )  # fmt: skip
    df, truth = pd.DataFrame(records), pd.DataFrame(truth)
    defects = plant_defects(df, seed)
    if len(truth):
        truth["record_id"] = df.loc[truth["row"], "record_id"].to_numpy()
    df.attrs["defects"] = defects
    return df, truth


def plant_defects(df: pd.DataFrame, seed: int = SEED) -> dict[str, list[int]]:
    """Plant quality problems in known rows, in place; returns the rows for each kind."""
    rng = np.random.default_rng(seed + 1)
    closed = df.index[df["status"] == "closed"].to_numpy()
    n_closed = DEFECTS["service_end_before_start"] + DEFECTS["closed_without_end"]
    if len(closed) < n_closed or len(df) < 200:
        return {}
    picked = rng.choice(closed, size=n_closed, replace=False)
    out = {"service_end_before_start": picked[: DEFECTS["service_end_before_start"]],
           "closed_without_end": picked[DEFECTS["service_end_before_start"]:]}  # fmt: skip
    pool = np.setdiff1d(df.index.to_numpy()[1:], picked)
    # A repeated record number copies the row above, so that row must not move.
    evens = pool[pool % 2 == 0]
    out["record_id_repeated"] = rng.choice(evens, size=DEFECTS["record_id_repeated"], replace=False)
    pool = np.setdiff1d(pool, np.concatenate([out["record_id_repeated"],
                                              out["record_id_repeated"] - 1]))  # fmt: skip
    others = ["postal_code_missing", "postal_code_malformed", "birth_date_in_future",
              "service_type_capitalization"]  # fmt: skip
    chosen = rng.choice(pool, size=sum(DEFECTS[k] for k in others), replace=False)
    at = 0
    for k in others:
        out[k] = chosen[at : at + DEFECTS[k]]
        at += DEFECTS[k]
    out = {k: sorted(int(r) for r in v) for k, v in out.items()}

    for r in out["service_end_before_start"]:
        start = dt.date.fromisoformat(df.at[r, "service_start"])
        df.at[r, "service_end"] = (start - dt.timedelta(days=int(rng.integers(1, 30)))).isoformat()
    df.loc[out["closed_without_end"], "service_end"] = None
    for r in out["record_id_repeated"]:
        df.at[r, "record_id"] = df.at[r - 1, "record_id"]
    df.loc[out["postal_code_missing"], "postal_code"] = None
    df.loc[out["postal_code_malformed"], "postal_code"] = df.loc[
        out["postal_code_malformed"], "postal_code"
    ].str[:-1]
    for r in out["birth_date_in_future"]:
        dob = df.at[r, "date_of_birth"]
        df.at[r, "date_of_birth"] = f"{int(dob[:4]) + 50}{dob[4:]}"
    df.loc[out["service_type_capitalization"], "service_type"] = df.loc[
        out["service_type_capitalization"], "service_type"
    ].str.upper()
    return out


def write(out_dir: str | Path, rows: int = ROWS, seed: int = SEED) -> list[Path]:
    """Write the dataset, the truth for its notes and the truth for its columns."""
    out_dir = Path(out_dir)
    df, truth = generate(rows, seed)
    paths = [
        write_table(df, out_dir / "student_services.csv"),
        write_table(truth, out_dir / "student_services_truth.csv"),
    ]
    meta = {
        "seed": seed,
        "rows": rows,
        "pii_columns": PII_COLUMNS,
        "text_columns": ["case_notes"],
        "planted_in_text": int(len(truth)),
        "extract_date": EXTRACT_DATE.isoformat(),
        "planted_defects": df.attrs.get("defects", {}),
    }
    path = out_dir / "student_services_truth.json"
    path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8", newline="\n")
    return paths + [path]
