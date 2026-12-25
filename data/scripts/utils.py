"""Source-independent rules for individual running performances."""
from __future__ import annotations

import csv
import fcntl
import hashlib
import json
import os
import shutil
from contextlib import contextmanager
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from itertools import zip_longest
from pathlib import Path

CAREER = "athlete_id sex competition_level distance_m time_s date".split()
SEASON = ["athlete_id", "season_id", *CAREER[1:]]
LEVELS = {"middle_school", "high_school", "collegiate", "open", "elite", "masters", "unknown"}
TRACK = frozenset({"indoor", "outdoor"})
TYPES = {"indoor", "outdoor", "xc", "road", "unknown"}
SEXES = {"M", "F", "X", "unknown"}
START_YEAR = 2000
MILE = Decimal("1609.344")
MARATHON = Decimal("42195")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse_time(raw, unit="s") -> Decimal:
    """Decimal seconds or M:SS[.f] / H:MM:SS[.f]. Numeric units must be explicit."""
    value = str(raw).strip()
    factors = {"s": Decimal(1), "cs": Decimal("0.01"), "ms": Decimal("0.001")}
    require(unit in factors, "Unknown time unit")
    if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value):
        seconds = Decimal(value) * factors[unit]
    else:
        require(unit == "s" and re.fullmatch(
            r"[0-9]+:(?:[0-5][0-9]:)?[0-5][0-9](?:\.[0-9]+)?", value
        ), f"Invalid or ambiguous race time {value!r}")
        fields = value.split(":")
        seconds = Decimal(fields[-1]) + 60 * int(fields[-2])
        if len(fields) == 3:
            seconds += 3600 * int(fields[0])
    require(seconds.is_finite() and seconds > 0, "Nonpositive or nonfinite time")
    return seconds


def normalize_distance(label: str) -> Decimal:
    """Require a complete, unit-bearing distance. Interpret no partial matches."""
    value = " ".join(label.casefold().split())
    known = {"marathon": MARATHON, "half marathon": MARATHON / 2,
             "half-marathon": MARATHON / 2, "mile": MILE, "one mile": MILE,
             "two miles": MILE * 2}
    if value in known:
        return known[value]
    match = re.fullmatch(
        r"([0-9]+(?:\.[0-9]+)?)\s*(m|met(?:er|re)s?|k|km|kilomet(?:er|re)s?|mi|miles?|yd|yards?)",
        value,
    )
    require(match, f"Unknown distance or event {label!r}")
    number, unit = match.groups()
    factor = Decimal(1)
    if unit.startswith("k"):
        factor = Decimal(1000)
    elif unit.startswith("mi"):
        factor = MILE
    elif unit.startswith("y"):
        factor = Decimal("0.9144")
    distance = Decimal(number) * factor
    require(distance.is_finite() and distance > 0, "Invalid distance")
    return distance


def excluded_event(label: str) -> str | None:
    """Negative evidence only. Each adapter must also establish that this is a race."""
    patterns = (
        ("relay", r"relay|\b(?:dmr|smr)\b|[0-9]+\s*[x×]\s*[0-9]+"),
        ("split", r"split|intermediate"),
        ("hurdles", r"hurdle"),
        ("steeplechase", r"steeple"),
        ("race_walk", r"walk"),
        ("field", r"jump|throw|discus|javelin|shot put|hammer|pole vault"),
        ("trail", r"trail"),
        ("ultra", r"ultra"),
        ("training", r"training|practice|workout"),
        ("unrecorded", r"convert|estimate|predict|equivalen|adjusted|projected"),
        ("combined_total", r"combined|points|(?:hept|dec|pent|hex)athlon\s+total"),
    )
    return next((reason for reason, pattern in patterns if re.search(pattern, label, re.I)), None)


def normalize_type(label: str) -> str:
    value = label.strip().lower()
    value = {"indoor track": "indoor", "outdoor track": "outdoor",
             "cross country": "xc", "cross-country": "xc", "road race": "road"}.get(value, value)
    return value if value in TYPES else "unknown"


def normalize_level(label: str) -> str:
    value = label.strip().lower().replace("_", " ")
    if value in {"collegiate club", "naia", "njcaa", "ncaa"} or re.fullmatch(
        r"ncaa (?:division |d)(?:i{1,3}|[123])", value
    ):
        return "collegiate"
    value = value.replace(" ", "_")
    return value if value in LEVELS else "unknown"


def parse_date(value: str) -> date | None:
    if not value:
        return None
    parsed = date.fromisoformat(value)
    require(parsed.isoformat() == value, "Dates must be YYYY-MM-DD")
    return parsed


def normalize_season(official="", *, day=None, year=None) -> str:
    if official and str(official).strip():
        return " ".join(str(official).split())
    return str(day.year if day else year or "")


def export_date(day=None, month="", year=None, season="", designated=None):
    if day:
        return day.isoformat(), "exact"
    if month:
        require(re.fullmatch(r"[0-9]{4}-(0[1-9]|1[012])", month), "Invalid month")
        return month, "month"
    years = re.findall(r"(?<!\d)[0-9]{4}(?!\d)", season)
    value = year or designated or (years[-1] if years else None)
    if not value:
        return "", "unavailable"
    require(re.fullmatch("[0-9]{4}", str(value)) and int(value) >= START_YEAR, "Invalid year")
    return str(value), "year" if year else "season"


def validate_date(value):
    if not value:
        return
    if len(value) == 10:
        parse_date(value)
    elif len(value) == 7:
        export_date(month=value)
    else:
        export_date(year=value)
    require(int(value[:4]) >= START_YEAR, "Pre-2000 date")


def number(value: Decimal) -> str:
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


@dataclass(frozen=True, slots=True)
class Performance:
    athlete_id: str
    sex: str
    competition_level: str
    distance_m: Decimal
    time_s: Decimal
    competition_type: str
    day: date | None
    season: str
    # Internal provenance. source_year must be independently known if the day is absent.
    source_year: int | None
    result_id: str
    meet_id: str
    round_name: str = ""
    date_source: str = "event"
    month: str = ""
    meet_start: date | None = None
    designated_year: int | None = None
    confirmed_in_scope: bool = False

    def date_info(self):
        return export_date(self.day, self.month, self.source_year, self.season, self.designated_year)

    def fields(self, aid, sid=None):
        ids = [aid] if sid is None else [aid, sid]
        return ids + [self.sex, self.competition_level, number(self.distance_m),
                      format(self.time_s, "f"), self.date_info()[0]]

    def race_key(self):
        # Two rounds at one meet can legitimately have identical times.
        return (self.athlete_id, self.meet_id, self.distance_m, self.round_name, self.time_s)

    def career_key(self):
        return self.athlete_id, self.distance_m

    def season_key(self):
        return self.athlete_id, self.distance_m, self.season

    def rank(self):
        date_quality = {"event": 0, "single_day": 1, "meet_start": 2}.get(self.date_source, 3)
        unknown = (self.sex, self.competition_level, self.competition_type).count("unknown")
        return (self.time_s, date_quality if self.day else 3, unknown,
                not self.season, self.day or date.max, self.result_id)

    def validate(self):
        require(isinstance(self.athlete_id, str) and self.athlete_id.strip() == self.athlete_id
                and self.athlete_id and self.result_id and self.meet_id, "Invalid identity")
        require(self.sex in SEXES and self.competition_level in LEVELS
                and self.competition_type in TYPES, f"Bad category at {self.result_id}")
        for value in (self.distance_m, self.time_s):
            require(value.is_finite() and value > 0, f"Invalid numeric value at {self.result_id}")
        if self.month:
            require(self.source_year is None or self.month[:4] == str(self.source_year), "Month and year conflict")
        validate_date(self.date_info()[0])
        require(self.date_info()[0] or self.confirmed_in_scope, "Uncertain historical eligibility")
        if self.day:
            require(self.source_year is None or self.day.year == self.source_year, "Date and year conflict")
        require(isinstance(self.season, str) and self.season == self.season.strip(), "Invalid season")


def deduplicate(records):
    unique = {}
    for row in records:
        row.validate()
        key = row.race_key()
        if key not in unique or row.rank() < unique[key].rank():
            unique[key] = row
    return list(unique.values())


DEFAULT_RATIO = Decimal("1.5")


def parse_ratio(value):
    try:
        ratio = Decimal(str(value))
    except ArithmeticError as error:
        raise ValueError("Expected a numeric minimum distance ratio") from error
    require(ratio.is_finite() and ratio >= 1, "Minimum distance ratio must be finite and >= 1")
    return ratio


def qualifies(distances, ratio=DEFAULT_RATIO):
    """Test a set of normalized distances once for the entire group."""
    return len(distances) >= 2 and max(distances) >= min(distances) * ratio


def track_only(records):
    """Restrict normalized results before deduplication, qualification and ranking."""
    return [row for row in records if row.competition_type in TRACK]


def filter_eligible(records, ratio=DEFAULT_RATIO):
    records = track_only(records)
    distances = defaultdict(set)
    for row in records:
        distances[row.athlete_id].add(row.distance_m)
    keep = {aid for aid, ds in distances.items() if qualifies(ds, ratio)}
    return [row for row in records if row.athlete_id in keep]


def select_bests(records, ratio=DEFAULT_RATIO):
    career, seasons = {}, {}
    for row in track_only(records):
        key = row.career_key()
        if key not in career or row.rank() < career[key].rank():
            career[key] = row
        if row.season:
            key = row.season_key()
            if key not in seasons or row.rank() < seasons[key].rank():
                seasons[key] = row
    periods = defaultdict(set)
    for aid, distance, season in seasons:
        periods[aid, season].add(distance)
    keep = {key for key, ds in periods.items() if qualifies(ds, ratio)}
    return ([career[k] for k in sorted(career)],
            [seasons[k] for k in sorted(seasons) if (k[0], k[2]) in keep])


def validate_bests(valid, eligible, career, seasons, ratio=DEFAULT_RATIO):
    """Recheck the complete pools, including winners' source metadata and the tie rule."""
    all_distances = defaultdict(set)
    ids = set()
    for row in valid:
        require(row.competition_type in TRACK, "Non-track record in candidate pool")
        row.validate()
        require(row.result_id not in ids, "Duplicate result identifier")
        ids.add(row.result_id)
        all_distances[row.athlete_id].add(row.distance_m)
    expected = [row for row in valid if qualifies(all_distances[row.athlete_id], ratio)]
    require(expected == eligible, "Wrong eligibility or missing performances")
    require(len({row.race_key() for row in valid}) == len(valid), "Duplicate performance")
    season_distances = defaultdict(set)
    for row in expected:
        if row.season:
            season_distances[row.athlete_id, row.season].add(row.distance_m)
    for output, key, seasonal in ((career, Performance.career_key, False),
                                  (seasons, Performance.season_key, True)):
        groups = defaultdict(list)
        for row in expected:
            if not seasonal or qualifies(season_distances[row.athlete_id, row.season], ratio):
                groups[key(row)].append(row)
        require(len(groups) == len(output), "Incorrect PB count")
        for row in output:
            candidates = groups.pop(key(row), [])
            require(candidates and row == min(candidates, key=Performance.rank),
                    f"Missing, duplicate or incorrect winner at {row.result_id}")
        require(not groups, "Missing PB keys")
    fastest = {row.career_key(): row.time_s for row in career}
    for row in seasons:
        require(fastest[row.career_key()] <= row.time_s, "Season beats career PB")


def assign_ids(mapping, eligible, seasons):
    """Append IDs only. The caller persists this mapping with the validated exports."""
    athletes = mapping.setdefault("athletes", {})
    periods = mapping.setdefault("seasons", {})
    require(set(athletes.values()) == {f"{i:06d}" for i in range(1, len(athletes)+1)},
            "Corrupt athlete mapping")
    for aid in sorted({r.athlete_id for r in eligible} - athletes.keys()):
        require(len(athletes) < 999999, "Athlete ID width exhausted")
        athletes[aid] = f"{len(athletes)+1:06d}"
    require(periods.keys() <= set(athletes.values()), "Unknown mapped athlete")
    for labels in periods.values():
        require(set(labels.values()) == {f"{i:02d}" for i in range(1, len(labels)+1)},
                "Corrupt season mapping")
    starts = {(r.athlete_id, r.season): date.max for r in seasons}
    for row in eligible:
        key = row.athlete_id, row.season
        if key in starts:
            starts[key] = min(starts[key], row.meet_start or row.day or date.max)
    for aid, label in sorted(starts, key=lambda k: (k[0], starts[k], k[1])):
        labels = periods.setdefault(athletes[aid], {})
        labels.setdefault(label, f"{len(labels)+1:02d}")
    return mapping


def identifiers(row, mapping, seasonal):
    aid = mapping["athletes"][row.athlete_id]
    return aid, mapping["seasons"][aid][row.season] if seasonal else None


def write_csv(path: Path, rows, mapping, seasonal=False):
    header = SEASON if seasonal else CAREER
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(header)
        for row in rows:
            writer.writerow(row.fields(*identifiers(row, mapping, seasonal)))
    keys = set()
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.reader(stream)
        require(next(reader) == header, "Incorrect export columns")
        for i, (actual, expected) in enumerate(zip_longest(reader, rows), 2):
            require(expected and actual and actual == expected.fields(*identifiers(expected, mapping, seasonal)),
                    f"CSV mismatch on line {i}")
            require(re.fullmatch("[0-9]{6}", actual[0]), "Invalid athlete ID")
            if seasonal:
                require(actual[1] == f"{int(actual[1]):02d}", "Invalid season ID")
            key = (actual[0], actual[1] if seasonal else "", Decimal(actual[-3]))
            require(key not in keys, "Duplicate export key")
            keys.add(key)
            validate_date(actual[-1])
            require(parse_time(actual[-2]) == expected.time_s and key[-1] == expected.distance_m,
                    "Numeric round-trip failed")


def _swap_paths(first, second):
    """macOS RENAME_SWAP exchanges both names in a single filesystem operation."""
    import ctypes

    swap = ctypes.CDLL(None, use_errno=True).renamex_np
    swap.argtypes = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint)
    swap.restype = ctypes.c_int
    if swap(os.fsencode(first), os.fsencode(second), 0x00000002):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(second))


def _targets(root, source):
    return {"metadata": root / "metadata" / source,
            "report.md": root / "reports" / f"{source}.md",
            "exports": root / "exports" / source}


def _checksums(path):
    """Only flat, regular files may be exchanged."""
    require(not path.is_symlink(), f"Unexpected link at {path}")
    if not path.exists():
        return None
    if path.is_file():
        return hashlib.sha256(path.read_bytes()).hexdigest()
    result = {}
    for item in path.iterdir():
        require(not item.is_symlink() and item.is_file(), f"Unexpected entry at {item}")
        if item.name != ".DS_Store":
            result[item.name] = hashlib.sha256(item.read_bytes()).hexdigest()
    return result


def _recover(stage, targets):
    pending = stage / "pending.json"
    if pending.exists():
        changes = json.loads(pending.read_text())
        for name in reversed(changes):
            live = targets[name]
            old, new = changes[name]
            actual = _checksums(live)
            if actual == old:
                continue
            saved = stage / name
            require(actual == new and _checksums(saved) == old,
                    f"Recovery conflict at {live}. Preserve {stage} for inspection.")
            if old is None:
                os.replace(live, saved)
            else:
                _swap_paths(saved, live)
        pending.unlink()
    if stage.exists():
        # Keep the ownership marker until the last cleanup step.
        for item in stage.iterdir():
            if item.name != ".managed":
                if item.is_dir() and not item.is_symlink():
                    shutil.rmtree(item)
                else:
                    item.unlink()
        (stage / ".managed").unlink(missing_ok=True)
        stage.rmdir()


@contextmanager
def update_area(root, source):
    """Serialize writers and recover before reading release or identity data."""
    targets = _targets(root, source)
    base = targets["metadata"].parent
    stage = base / f".{source}.update"
    for path in (base, root / "exports", root / "reports",
                 root / "raw_data", root / "raw_data" / source, stage, *targets.values()):
        require(not path.is_symlink(), f"Unexpected link at {path}")
    for folder in (base, root / "exports", root / "reports"):
        folder.mkdir(parents=True, exist_ok=True)
    fd = os.open(base, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if stage.exists():
            require((stage / ".managed").is_file() or not any(stage.iterdir()),
                    f"Unrecognized staging directory {stage}")
            _recover(stage, targets)
        for path in targets.values():
            _checksums(path)
        stage.mkdir()
        (stage / ".managed").touch()
        try:
            yield stage
        finally:
            _recover(stage, targets)
    finally:
        os.close(fd)


def publish(root, source, stage):
    """Keep displaced originals until all three destinations verify."""
    targets = _targets(root, source)
    changes = {}
    for name, live in targets.items():
        old, new = _checksums(live), _checksums(stage / name)
        require(new and (old is None or type(old) is type(new)), f"Invalid layout at {live}")
        if isinstance(old, dict):
            require(old.keys() <= new.keys(), f"Unmanaged files at {live}")
        if old != new:
            changes[name] = [old, new]
    if not changes:
        return
    journal = stage / "pending.json"
    draft = stage / "pending.part"
    draft.write_text(json.dumps(changes))
    os.replace(draft, journal)
    for name, (old, new) in changes.items():
        live = targets[name]
        if old is None:
            os.replace(stage / name, live)
        else:
            _swap_paths(stage / name, live)
    for name, (_, new) in changes.items():
        require(_checksums(targets[name]) == new, f"Publication failed for {name}")
    journal.unlink()
