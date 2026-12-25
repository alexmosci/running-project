"""Independent full-export check. No collector or normalization functions are imported.

The fixed event-ID reference below was inspected against NRCD v2.1.0 only.
Never assume IDs and exceptions are the same in a newly published version.
"""
import csv
import hashlib
import io
import json
import unittest
from collections import defaultdict
from fractions import Fraction
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
CURRENT = ROOT / "metadata/nrcd"
CAREER = "athlete_id sex competition_level distance_m time_s date".split()
SEASON = ["athlete_id", "season_id", *CAREER[1:]]
DISTANCES = dict(enumerate(
    "55 60 100 200 300 400 500 600 800 1000 1500 1600 1609.344 3000 3200 3218.688 5000 10000"
    .split(), 1))
DISTANCES.update({47: "6000", 48: "8000", 49: "6437.376", 50: "8046.72", 51: "21097.5",
                  52: "42195", 57: "16093.44", 58: "4000", 59: "7000", 62: "4200"})
SPORT = {"1": "xc", "2": "indoor", "3": "outdoor", "4": "road"}


def rows(z, name):
    path, = [item for item in z.namelist() if item.endswith("/" + name + ".csv")]
    with z.open(path) as binary, io.TextIOWrapper(binary, newline="", encoding="utf-8-sig") as stream:
        yield from csv.DictReader(stream)


def hundredths(clock):
    whole, fraction = clock.split(".")
    if len(fraction) != 2:
        raise ValueError("Recheck raw time precision")
    sec = 0
    for field in whole.split(":"):
        sec = 60 * sec + int(field)
    return sec * 100 + int(fraction)


def raw_day(meet, event_dates):
    start = meet["start_date"]
    finish = meet["end_date"] or start
    if event_dates:
        if len(event_dates) == 1:
            day, = event_dates
            if start <= day <= finish:
                return day, 0
        return "", 3
    if start != finish:
        return "", 3
    return start, 1 if meet["end_date"] else 2


class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not (CURRENT / "summary.json").exists():
            raise unittest.SkipTest("Collect a real release first")
        cls.info = json.loads((CURRENT / "summary.json").read_text())
        cls.tag = cls.info["release"]["version"]
        cls.archive = ROOT / "raw_data/nrcd" / cls.tag / "source.zip"

    def test_physical_storage(self):
        self.assertEqual({p.name for p in CURRENT.iterdir() if p.name != ".DS_Store"},
                         {"ids.json", "summary.json", "events.csv", "review.csv", "provenance.csv"})
        for path in (*CURRENT.iterdir(), ROOT / "reports/nrcd.md", self.archive,
                     self.archive.parent / "manifest.json", *(ROOT / "exports/nrcd").glob("*.csv")):
            self.assertTrue(path.is_file())
            self.assertEqual(path.resolve(), path)
        self.assertFalse((CURRENT.parent / ".nrcd.update").exists())

    def test_checksums_columns_and_keys(self):
        self.assertEqual(hashlib.sha256(self.archive.read_bytes()).hexdigest(),
                         self.info["release"]["sha256"])
        out = ROOT / "exports/nrcd"
        self.assertFalse(out.is_symlink())
        self.assertEqual({p.name for p in out.iterdir() if p.name != ".DS_Store"}, {"career_pbs.csv", "season_pbs.csv"})
        for scope in ("career", "season"):
            path = out / f"{scope}_pbs.csv"
            self.assertFalse(path.is_symlink())
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),
                             self.info["csv_sha256"][path.name])
            with path.open(newline="") as stream:
                data = csv.DictReader(stream)
                self.assertEqual(data.fieldnames, SEASON if scope == "season" else CAREER)
                keys = set()
                for row in data:
                    key = row["athlete_id"], row["distance_m"]
                    if scope == "season":
                        key += (row["season_id"],)
                        self.assertRegex(row["season_id"], r"^(?:0[1-9]|[1-9][0-9]+)$")
                    self.assertRegex(row["athlete_id"], r"^[0-9]{6}$")
                    self.assertNotIn(key, keys)
                    keys.add(key)
                self.assertEqual(len(keys), self.info[scope]["rows"])

    def test_all_v210_winners_against_original_tables(self):
        if self.tag != "v2.1.0":
            self.skipTest("Review event IDs and special cases for the new NRCD version")
        distances = defaultdict(set)
        ids = json.loads((CURRENT / "ids.json").read_text())
        periods = defaultdict(set)
        reference = {"career": {}, "season": {}}
        with ZipFile(self.archive) as z:
            athletes = {r["athlete_id"]: r["gender"] for r in rows(z, "athlete")}
            meets = {r["meet_id"]: r for r in rows(z, "meet")}
            walks = {r["result_id"] for r in rows(z, "joined") if r["Racewalk"] == "Y"}
            self.assertEqual((len(athletes), len(meets), len(walks)), (31786, 1423, 9))
            days = defaultdict(set)
            for c in rows(z, "course_details"):
                if not c["discipline_signature"] and c["date_of_event"]:
                    key = (c["meet_id"], c["running_event_id"], c["gender"], c["event_type"])
                    days[key].add(c["date_of_event"])
            count = accepted = 0
            for r in rows(z, "result"):
                count += 1
                rid, aid, mid, eid = (r[k] for k in ("result_id", "athlete_id", "meet_id", "running_event_id"))
                # Includes only confirmed flat event IDs. All 14 Mile rows are the two-start challenge.
                if int(eid) not in DISTANCES or rid in walks or rid == "80668":
                    continue
                if r["event_type"] in {"Elimination Mile", "Jeans 1600m", "Backwards 100m"}:
                    continue
                self.assertFalse(any(r[f] for f in ("athlete_id_2", "athlete_id_3", "athlete_id_4",
                                                     "relay_split", "relay_split_2", "relay_split_3")))
                meet = meets[mid]
                if meet["sport_id"] not in {"2", "3"}:
                    continue
                accepted += 1
                sex, d, sport = athletes[aid], DISTANCES[int(eid)], SPORT[meet["sport_id"]]
                distances[aid].add(d)
                year, month, _ = map(int, meet["start_date"].split("-"))
                self.assertGreaterEqual(year, 2000)
                season = f"{year}-{sport}"
                if sport == "indoor":
                    self.assertIn(month, (1, 2, 3, 12))
                    winter = year if month == 12 else year - 1
                    season = f"{winter}-{winter+1}-indoor"
                day, quality = raw_day(meet, days[mid, eid, sex, r["event_type"]])
                level = "elite" if mid == "1499" else "collegiate"
                time = hundredths(r["result_time"])
                self.assertGreater(time, 0)
                periods[aid, season].add(d)
                stamp = day
                if not stamp:
                    months = {meet["start_date"][:7], (meet["end_date"] or meet["start_date"])[:7]}
                    months.update(t[:7] for t in days[mid, eid, sex, r["event_type"]])
                    stamp = months.pop() if len(months) == 1 else str(year)
                fields = [sex, level, d, f"{time // 100}.{time % 100:02}", stamp]
                candidate = (time, quality, day, rid), fields, sport
                for scope, key in (("career", (aid, d)), ("season", (aid, d, season))):
                    best = reference[scope]
                    best[key] = min(best.get(key, candidate), candidate)
        self.assertEqual(count, 143868)
        self.assertEqual(accepted, self.info["valid"]["rows"])
        threshold = Fraction(self.info["settings"]["min_distance_ratio"])

        def qualifies(values):
            ds = set(map(Fraction, values))
            return len(ds) >= 2 and max(ds) / min(ds) >= threshold

        eligible = {aid for aid, ds in distances.items() if qualifies(ds)}
        self.assertEqual(len(eligible), self.info["eligible"]["athletes"])
        with (CURRENT / "provenance.csv").open(newline="") as source:
            provenance = {(p["export"], int(p["line"])): (p["result_id"], p["competition_type"]) for p in csv.DictReader(source)}
        for scope in ("career", "season"):
            expected = {}
            for key, (rank, fields, sport) in reference[scope].items():
                aid, distance = key[:2]
                if aid not in eligible:
                    continue
                prefix = [ids["athletes"][aid]]
                if scope == "season":
                    if not qualifies(periods[aid, key[2]]):
                        continue
                    prefix.append(ids["seasons"][prefix[0]][key[2]])
                expected[(*prefix, distance)] = rank, prefix + fields, sport
            with (ROOT / "exports/nrcd" / f"{scope}_pbs.csv").open(newline="") as stream:
                reader = csv.reader(stream)
                self.assertEqual(next(reader), SEASON if scope == "season" else CAREER)
                for line, row in enumerate(reader, 2):
                    key = (row[0], row[3]) if scope == "career" else (row[0], row[1], row[4])
                    rank, fields, key_sport = expected.pop(key)
                    self.assertEqual(row, fields, f"Wrong winner or metadata at {scope} line {line}")
                    self.assertEqual(provenance.pop((scope, line)), (rank[-1], key_sport))
            self.assertEqual(len(expected), 0)
        self.assertEqual(len(provenance), 0)
