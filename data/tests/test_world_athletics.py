"""World Athletics checks use local data and synthetic fixtures, never the network."""
import csv
import json
import tempfile
import unittest
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

from scripts.world_athletics import discipline
from scripts.world_athletics_source import Archive, list_data, meet_page, SOURCE
from scripts.collect_world_athletics import ROOT, window
from scripts.utils import CAREER, SEASON


class DirectHTTPTests(unittest.TestCase):
    def test_wrong_annual_page(self):
        data = {"pagination": {"page": 1}, "data": {"results": []}}
        with self.assertRaisesRegex(ValueError, "Wrong annual page"):
            list_data(("1:"+json.dumps(data)).encode(), 2026, 2)

    def test_wrong_meet_day(self):
        with self.assertRaisesRegex(ValueError, "wrong meet day"):
            meet_page(b'1:{"selectedDay":"1"}', "7212925", "2")

    def test_event_guards(self):
        def event(code, name):
            return discipline(dict(code=code, disciplineName="Women's "+name, context={"isRelay":False}))
        self.assertEqual(event("MILEsh","Mile Short Track"), ("F",Decimal("1609.344")))
        self.assertEqual(event("600ysh","600 Yards Short Track")[1], Decimal("548.64"))
        self.assertEqual(event("10K","10,000 Metres")[1], 10000)
        self.assertIsNone(event("MILER","Mile"))
        self.assertIsNone(event("400H","400 Metres Hurdles"))
        self.assertIsNone(event("3KWsh","3000 Metres Race Walk Short Track"))
        self.assertIsNone(event("100","100 Metres Split"))
        with self.assertRaises(ValueError):
            event("200","100 Metres")

    def test_resume_and_integrity(self):
        with tempfile.TemporaryDirectory(dir=ROOT/"tests") as tmp:
            access = Mock()
            access.get.side_effect = [b'{"count":0,"documents":[]}', TimeoutError()]
            with Archive(Path(tmp), access) as db:
                key, sha, _ = db.calendar("2000-01-01", "2000-01-02", 0)
                with self.assertRaises(TimeoutError):
                    db.calendar("2001-01-01", "2001-01-02", 0)
            with Archive(Path(tmp), access) as db:
                self.assertEqual(db.calendar("2000-01-01", "2000-01-02", 0)[1], sha)
                self.assertEqual(access.get.call_count, 2)
                with self.assertRaises(ValueError):
                    db.load(key, "bad")

    def test_window_follows_days(self):
        from datetime import date
        db = Mock()
        options = [{"value":"1"}, {"value":"2"}]
        db.calendar.return_value = ("index","hash",{"count":1,"documents":[
            {"Id":"123", "CompetitionDisciplineCategories":[{"Label":"Track and Field"}]}]})
        db.meet.side_effect = [(k, "sha", {"dayOptions":options}) for k in ("first","second")]
        self.assertEqual(set(window(db, date(2024,1,1), date(2024,1,2))), {"index","first","second"})
        db.meet.assert_called_with("123","2")


class PilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.meta = ROOT/"metadata"/SOURCE
        if not (cls.meta/"summary.json").exists():
            raise unittest.SkipTest("WA pilot not yet published")
        cls.info = json.loads((cls.meta/"summary.json").read_text())
        with Archive(ROOT) as db:
            cls.pages = {k:db.load(k,h) for k,h in cls.info["pages"].items()}

    def test_pagination_and_days(self):
        if "list/2026/10229684/1" not in self.pages:
            self.skipTest("Pilot diagnostics absent")
        lists = [self.pages[f"list/2026/10229684/{i}"] for i in (1,2)]
        self.assertEqual([d["pagination"]["page"] for d in lists], [1,2])
        self.assertEqual(len({r["athleteId"] for d in lists for r in d["rows"]}), 100)
        for day in range(1,4):
            m = self.pages[f"meet/7212925/{day}"]
            self.assertEqual(int(m["selectedDay"]), day)
            self.assertEqual(m["dayOptions"][day-1]["label"], f"{10+day} SEP 2026")

    def test_pilot_winners_from_source_fields(self):
        # Independent enumeration of the pilot's flat disciplines and numeric times.
        from datetime import datetime
        if len(self.pages) != 29:
            self.skipTest("Review additional events before extending pilot reference")
        ids = json.loads((self.meta/"ids.json").read_text())
        best = defaultdict(dict)
        rows = 0
        for key, m in self.pages.items():
            if not key.startswith("meet/"):
                continue
            label = next(d["label"] for d in m["dayOptions"] if str(d["value"]) == str(m["selectedDay"]))
            day = datetime.strptime(label, "%d %b %Y").date().isoformat()
            for race in m["races"]:
                title = race["disciplineName"].split(" ",1)[-1].removesuffix(" Short Track")
                if title == "Mile":
                    distance = Decimal("1609.344")
                elif title.endswith(" Metres") and title.split()[0].replace(",","").isdigit():
                    distance = Decimal(title.split()[0].replace(",",""))
                else:
                    continue
                for row in race["rows"]:
                    if row["result"] in ("DNF", "DNS", "DQ"):
                        continue
                    seconds = Decimal(0)
                    for unit in row["result"].split(":"):
                        seconds = seconds*60 + Decimal(unit)
                    aid = str(row["athleteId"])
                    rows += 1
                    for period in ("",day[:4]):
                        marks = best[aid,period]
                        if distance not in marks or marks[distance][0] > seconds:
                            marks[distance] = seconds, {day}
                        elif marks[distance][0] == seconds:
                            marks[distance][1].add(day)
        self.assertEqual(rows, self.info["valid"])
        for scope, header in (("career",CAREER),("season",SEASON)):
            expected = {}
            for (aid,period), marks in best.items():
                if bool(period) != (scope=="season"):
                    continue
                if len(marks)<2 or max(marks)<Decimal(self.info["ratio"])*min(marks):
                    continue
                mapped = ids["athletes"][aid]
                sid = ids["seasons"][mapped][period] if period else ""
                for distance, winner in marks.items():
                    expected[mapped,sid,distance] = winner
            with (ROOT/"exports"/SOURCE/f"{scope}_pbs.csv").open() as f:
                reader = csv.DictReader(f)
                self.assertEqual(reader.fieldnames, header)
                for row in reader:
                    mark, dates = expected.pop((row["athlete_id"],row.get("season_id",""),Decimal(row["distance_m"])))
                    self.assertEqual(Decimal(row["time_s"]),mark)
                    self.assertIn(row["date"],dates)
            self.assertFalse(expected)
