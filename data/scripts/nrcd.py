"""Interpret the relational NRCD public dataset without expanding one-to-many joins."""
import csv
import io
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from zipfile import ZipFile

from .utils import (
    START_YEAR, Performance, excluded_event, normalize_distance,
    normalize_level, normalize_season, normalize_type, parse_date, parse_time, require,
)

# These are descriptors in result.event_type, *not* distance definitions.
# Keep separately timed flat race components of multi-events, never totals.
ROUNDS = {
    "", "finals", "final", "prelims", "pelims", "semis", "1st round", "round 1",
    "championship", "qualifying", "fr/so", "jr/sr/grad", "junior/senior/grad",
    "freshman/sophomore", "freshman/sophmore", "a race", "b race", "men's a race",
    "men's b race", "women's a race", "women's b race", "men a", "men b", "women a",
    "women b", "open", "half marathon", "unseeded", "crimson", "collegiate", "seeded",
    "invite", "college 5k men", "college 5k women", "invitational", "mixed club",
    "open prelims", "open finals", "sprint", "heptathlon", "hexathlon",
}
SPECIAL = {"jeans 1600m", "elimination mile", "backwards 100m"}
XC_SERIES = {"chip trails", "chip trails invitational", "chips trails invitational",
             "charlotte mcalpine trail race"}
RELAY_FIELDS = ("athlete_id_2", "athlete_id_3", "athlete_id_4",
                "relay_split", "relay_split_2", "relay_split_3")
RESULT_COLUMNS = set(("result_id team_id athlete_id grade athlete_id_2 grade_2 athlete_id_3 "
                      "grade_3 athlete_id_4 grade_4 running_event_id event_type result_time "
                      "relay_split relay_split_2 relay_split_3 wind meet_id").split())


def table(archive, name, needed):
    files = [p for p in archive.namelist() if p.endswith(f"/{name}.csv")]
    require(len(files) == 1, f"Missing or ambiguous table {name}")
    with archive.open(files[0]) as binary, io.TextIOWrapper(
        binary, encoding="utf-8-sig", newline=""
    ) as source:
        reader = csv.DictReader(source)
        header = reader.fieldnames or []
        require(len(set(header)) == len(header) and set(needed) <= set(header),
                f"Inspect new {name} schema. Required fields {needed}")
        if name == "result":
            require(set(header) == RESULT_COLUMNS, "Inspect changes to the result schema")
        if name in {"result", "athlete", "meet", "joined", "running_event"}:
            require(not any("season" in col.casefold() for col in header),
                    "New season field found. Review the official season mapping.")
        for row in reader:
            require(None not in row and None not in row.values(), f"Malformed {name} record")
            yield row


def index(archive, name, key, columns):
    items = {}
    for row in table(archive, name, (key, *columns)):
        uid = row[key]
        require(uid.isascii() and uid.isdigit() and uid not in items, f"Bad {name} identifier")
        items[uid] = row
    require(items, f"Empty {name} table")
    return items


def nrcd_season(when: date, sport: str) -> str:
    # NRCD season headings use two school years for winter and one year otherwise.
    year = when.year
    if sport == "indoor":
        end = year + int(when.month == 12)
        return normalize_season(f"{end-1}-{end}-indoor")
    return normalize_season(f"{year}-{sport}")


def choose_date(start, end, event_dates):
    """Use exact matches only. A proper single-day meet is a documented proxy."""
    if end and end < start:
        return None, "reversed_meet"
    if event_dates:
        if len(event_dates) == 1:
            event_day = next(iter(event_dates))
            if start <= event_day <= (end or start):
                return event_day, "event"
        return None, "conflicting_dates"
    if end is None:
        return start, "meet_start"
    if end == start:
        return start, "single_day"
    return None, "multi_day"


def definition(label):
    reason = excluded_event(label)
    if reason:
        return None, reason
    try:
        return normalize_distance(label), None
    except ValueError:
        return None, "review_event"


def result_issue(row, label, meet_name, sport, flags):
    if flags[0] == "Y":
        return "race_walk"
    if any(row[key] for key in RELAY_FIELDS):
        return "relay_or_split"
    detail = row["event_type"].casefold().strip()
    if flags[1] == "Y" or detail in SPECIAL:
        return "review_special_format"
    if detail not in ROUNDS:
        return excluded_event(detail) or "review_event_type"
    if detail == "half marathon" and label != "Half Marathon":
        return "review_event_type"
    if detail.startswith("college 5k") and label != "5000m":
        return "review_event_type"
    if label == "14 Mile" and meet_name.casefold() in {"tar heel ten miler", "the tar heel 10 miler"}:
        return "two_race_total"
    name = meet_name.casefold()
    if re.search(r"\b(?:trails?|ultra\w*|training|workout|practice|virtual|time trial)\b", name):
        if not (sport == "xc" and name in XC_SERIES or
                sport == "outdoor" and name == "ac training open"):
            return "review_meet"
    if sport == "unknown":
        return "review_sport"
    return None


@dataclass
class Audit:
    raw: Counter = field(default_factory=Counter)
    excluded: Counter = field(default_factory=Counter)
    flags: Counter = field(default_factory=Counter)
    review: list = field(default_factory=list)
    events: Counter = field(default_factory=Counter)

    def note(self, row, reason, status="retained"):
        self.flags[reason] += 1
        self.review.append((row["result_id"], row["meet_id"], row["running_event_id"],
                            status, reason))

    def drop(self, row, reason):
        self.excluded[reason] += 1
        if reason.startswith("review_") or reason in {"invalid_time", "two_race_total"}:
            self.note(row, reason, "excluded")


def join_flags(archive, audit):
    # Joined rows repeat across course details. Collapse only after checking consistency.
    fields = ("result_id", "athlete_id", "meet_id", "running_event_id", "Racewalk", "Jeans")
    flags = {}
    for row in table(archive, "joined", fields):
        audit.raw["joined_rows"] += 1
        rid = row["result_id"]
        value = tuple(row[col] for col in fields[1:])
        require(all(v in ("Y", "N") for v in value[-2:]), f"Unexpected flags on {rid}")
        require(flags.setdefault(rid, value) == value, f"Conflicting joined records for {rid}")
    audit.raw["joined_unique_results"] = len(flags)
    return flags


def course_index(archive, audit):
    dates = defaultdict(set)
    estimates = set()
    columns = ("meet_id", "running_event_id", "gender", "event_type",
               "discipline_signature", "date_of_event", "estimated_course_distance")
    for row in table(archive, "course_details", columns):
        audit.raw["course_details"] += 1
        signature = row["discipline_signature"]
        require(signature in {"", "Racewalk"}, "Check unfamiliar course discipline")
        if signature:
            continue
        key = tuple(row[c] for c in columns[:4])
        if row["date_of_event"]:
            dates[key].add(parse_date(row["date_of_event"]))
        if row["estimated_course_distance"]:
            estimates.add(key)
    return dates, estimates


def read_nrcd(path):
    audit = Audit()
    records = []
    with ZipFile(path) as archive:
        athletes = index(archive, "athlete", "athlete_id", ["gender"])
        sports = index(archive, "sport", "sport_id", ["sport_name"])
        meets = index(archive, "meet", "meet_id", ["sport_id", "start_date", "end_date", "meet_name"])
        events = index(archive, "running_event", "running_event_id", ["event_name"])
        definitions = {eid: definition(event["event_name"]) for eid, event in events.items()}
        dates, estimates = course_index(archive, audit)
        flags = join_flags(archive, audit)
        audit.raw.update(athletes=len(athletes), meets=len(meets), event_definitions=len(events))
        primary = set()
        team_members = set()
        for row in table(archive, "result", RESULT_COLUMNS):
            audit.raw["results"] += 1
            rid, aid, mid, eid = (row[k] for k in (
                "result_id", "athlete_id", "meet_id", "running_event_id"))
            identity = flags.pop(rid, ())
            require(rid.isascii() and rid.isdigit() and identity[:3] == (aid, mid, eid),
                    f"Repeated result or inconsistent joined identity at {rid}")
            primary.add(aid)
            for k in RELAY_FIELDS[:3]:
                if row[k]:
                    team_members.add(row[k].removesuffix(".0"))
            sex = athletes[aid]["gender"] or "unknown"
            meet = meets[mid]
            name = meet["meet_name"]
            sport = normalize_type(sports[meet["sport_id"]]["sport_name"])
            label = events[eid]["event_name"]
            distance, reason = definitions[eid]
            reason = reason or result_issue(row, label, name, sport, identity[-2:])
            audit.events[(eid, label, reason or "flat")] += 1
            if reason:
                audit.drop(row, reason)
                continue
            start = parse_date(meet["start_date"])
            end = parse_date(meet["end_date"])
            if not start or (end and end.year != start.year):
                audit.drop(row, "review_uncertain_year")
                continue
            if start.year < START_YEAR:
                audit.drop(row, "before_2000")
                continue
            if start > date.today():
                audit.drop(row, "review_future")
                continue
            try:
                seconds = parse_time(row["result_time"])
            except ValueError:
                audit.drop(row, "invalid_time")
                continue
            # In this release all long individual results are clock strings except
            # one 8 km mark written as 3754.00. Never insert a missing colon.
            if ":" not in row["result_time"] and distance >= 1000:
                audit.drop(row, "review_long_plain_time")
                continue
            key = (mid, eid, sex, row["event_type"])
            day, origin = choose_date(start, end, dates.get(key))
            if origin in ("reversed_meet", "conflicting_dates"):
                audit.note(row, origin)
            if key in estimates:
                audit.note(row, "course_estimate_present")
            if ("indoor" in name.casefold() and sport == "outdoor" or
                    "outdoor" in name.casefold() and sport == "indoor"):
                audit.note(row, "meet_name_sport_conflict")
            if sport == "xc" and name.casefold() in XC_SERIES:
                audit.note(row, "reviewed_xc_series")
            if row["event_type"].casefold() in {"hexathlon", "heptathlon"}:
                audit.note(row, "timed_flat_component")
            # Review only. No performance thresholds restrict eligibility.
            if distance < seconds * Decimal("2.2") or distance > seconds * Decimal("10.5"):
                audit.note(row, "unusual_speed")
            level = normalize_level("collegiate club")
            if name == "World Athletics Indoor Championships":
                level = normalize_level("elite")
                audit.note(row, "explicit_world_championship")
            # Retain a month only when the meet bounds and all event evidence agree.
            months = {d.isoformat()[:7] for d in (start, end or start, *dates.get(key, ()))}
            month = months.pop() if not day and len(months) == 1 else ""
            records.append(Performance(
                aid, sex, level, distance, seconds, sport, day,
                nrcd_season(day or start, sport), start.year, rid, mid,
                row["event_type"], origin, month, start,
            ))
        require(not flags, "Orphan joined entries")
        require(primary | team_members == set(athletes), "Athlete table differs from result roster")
        audit.raw["primary_athletes"] = len(primary)
        audit.raw["additional_relay_only_ids"] = len(team_members - primary)
        require(audit.raw["results"] == len(records) + audit.excluded.total(), "Row counts disagree")
        require(all(row.season for row in records), "Missing NRCD season")
        return records, audit
