"""All performances in this file are synthetic. Exports here use private temp folders."""
import csv
import tempfile
import unittest
from dataclasses import replace
from datetime import date
from decimal import Decimal as D
from pathlib import Path

from scripts.utils import (
    Performance, assign_ids, export_date, validate_date, deduplicate, excluded_event, filter_eligible,
    normalize_distance, normalize_level, normalize_season, normalize_type, parse_date, parse_time,
    select_bests, validate_bests, write_csv, parse_ratio,
)


def example(rid, distance="800", seconds="110.80", year=2024, sport="indoor", **changes):
    row = Performance("001", "F", "collegiate", D(distance), D(seconds), sport,
                      date(year, 2, 12), str(year), year, rid, "meet" + rid)
    return replace(row, **changes)


class ParsingTests(unittest.TestCase):
    def test_clock_formats_and_precision(self):
        for raw, expected in (("49.21", "49.21"), ("1:53.24", "113.24"),
                              ("4:15.320", "255.320"), ("1:04:32", "3872"),
                              ("01:10.30", "70.30"), ("0:35.08", "35.08"),
                              ("67:04.10", "4024.10"), ("1:06:30.00", "3990.00")):
            with self.subTest(raw=raw):
                self.assertEqual(str(parse_time(raw)), expected)

    def test_explicit_numeric_units(self):
        self.assertEqual(parse_time(12340, "ms"), D("12.34"))
        self.assertEqual(parse_time(1234, "cs"), D("12.34"))
        self.assertEqual(parse_time(1234), D(1234))
        with self.assertRaises(ValueError):
            parse_time("0:19.31", "cs")
        with self.assertRaises(ValueError):
            parse_time("11", "ticks")

    def test_non_finishes_malformed_times_and_estimates(self):
        for value in (None, "", " ", "NaN", "Infinity", "-1", 0, "0:00.0", "DNF", "DNS",
                      "DQ", "DSQ", "NT", "9:5", "1:60.00", "1:85:00", "1:2:03", "1:2:3:4",
                      "5:15h", "12.34*", "12.45 DQ", "11s", "10,40", "~12.3", "12.0c"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_time(value)

    def test_distances(self):
        for label, expected in (("Mile", "1609.344"), ("2 Mile", "3218.688"),
                                ("two miles", "3218.688"), ("4 mi", "6437.376"),
                                ("half marathon", "21097.5"), ("Marathon", "42195"),
                                ("4.2K", "4200"), ("110 yards", "100.584"),
                                ("0.1 km", "100"), ("123.45 metres", "123.45")):
            self.assertEqual(normalize_distance(label), D(expected))
        self.assertEqual(len({normalize_distance(s) for s in ("5K", "5.0 km", "5000m")}), 1)
        self.assertNotEqual(normalize_distance("1600m"), normalize_distance("Mile"))
        for missing in ("XC", "short course", "", "5", "0.0m", "1-2 miles", "5K approx"):
            with self.assertRaises(ValueError):
                normalize_distance(missing)

    def test_event_exclusions(self):
        for name in ("100m hurdles", "3000m Steeplechase", "5K Walk", "racewalking", "4x400m",
                     "4 × 200m", "SMR", "DMR", "Swedish relay", "200m split", "Long Jump",
                     "Pole Vault", "Combined total", "500m practice", "5K predicted", "10K trail",
                     "ultramarathon", "estimated 1 mile", "800m converted", "200m training"):
            with self.subTest(name=name):
                self.assertIsNotNone(excluded_event(name))
                with self.assertRaises(ValueError):
                    normalize_distance(name)

    def test_partial_dates(self):
        self.assertEqual(export_date(month="2026-05"), ("2026-05", "month"))
        self.assertEqual(export_date(year=2024), ("2024", "year"))
        self.assertEqual(export_date(season="2025–2026"), ("2026", "season"))
        self.assertEqual(export_date(season="2025–2026", designated=2025), ("2025", "season"))
        self.assertEqual(export_date(), ("", "unavailable"))
        example("1", day=None, source_year=None, season="", confirmed_in_scope=True).validate()
        for value in ("2025-13", "2022-02-29", "24", "1999", "2024-1"):
            with self.assertRaises(ValueError):
                validate_date(value)

    def test_normalization(self):
        self.assertEqual(normalize_type("Cross Country"), "xc")
        self.assertEqual(normalize_type("Indoor Track"), "indoor")
        self.assertEqual(normalize_type("Road Race"), "road")
        for label in ("NCAA Division I", "NCAA Division II", "NCAA D3", "NAIA", "NJCAA", "Collegiate club"):
            self.assertEqual(normalize_level(label), "collegiate")
        self.assertEqual(normalize_level("high school"), "high_school")
        self.assertEqual(normalize_level("unspecified"), "unknown")
        self.assertEqual(normalize_type(""), "unknown")
        day = parse_date("2024-12-30")
        self.assertEqual(normalize_season("2024–25 indoor", day=day), "2024–25 indoor")
        self.assertEqual(normalize_season(day=day), "2024")
        self.assertEqual(normalize_season(year=2023), "2023")
        self.assertEqual(normalize_season(), "")
        self.assertIsNone(parse_date(""))
        for value in ("20240203", "2024-02-30", "03/05/2025"):
            with self.assertRaises(ValueError):
                parse_date(value)


class PBTests(unittest.TestCase):
    def test_non_track_never_extends_a_group(self):
        track = [example("1"), example("2", distance="1000")]
        for sport in ("road", "xc", "unknown", "trail"):
            rows = track + [example("3", distance="5000", sport=sport)]
            self.assertEqual(filter_eligible(rows), [])
            self.assertEqual(select_bests(rows)[1], [])

    def test_faster_non_track_is_replaced_by_track(self):
        a = example("1", distance="3000", seconds="550")
        b = example("2", distance="5000", seconds="980", sport="outdoor")
        c = example("3", distance="5000", seconds="960", sport="xc")
        pool = [a, b, c]
        self.assertEqual(filter_eligible(pool), [a, b])
        self.assertEqual(select_bests(pool), ([a, b], [a, b]))
        with self.assertRaises(ValueError):
            validate_bests(pool, pool, [a, c], [a, c])

    def test_ratio_boundary_and_all_intermediates(self):
        rows = [example(str(i), distance=d) for i, d in enumerate(("400", "500", "600"))]
        self.assertEqual(filter_eligible(rows), rows)
        self.assertEqual(select_bests(rows), (rows, rows))
        validate_bests(rows, rows, rows, rows)
        with self.assertRaises(ValueError):
            validate_bests(rows, rows, rows, rows[::2])
        self.assertFalse(filter_eligible(rows, parse_ratio("1.5001")))
        self.assertFalse(filter_eligible(rows[1:]))
        self.assertEqual(filter_eligible(rows[1:], D("1")), rows[1:])

    def test_season_ratio_independent_of_career(self):
        rows = [example("a", distance="400"), example("b", distance="500"),
                example("c", distance="800", year=2025), example("d", distance="1500", year=2025)]
        self.assertEqual(select_bests(filter_eligible(rows)), (rows, rows[2:]))
        self.assertEqual(select_bests(filter_eligible(rows, D("2")), D("2")), (rows, []))
        with self.assertRaises(ValueError):
            validate_bests(rows, rows, rows, rows)

    def test_invalid_ratios(self):
        for value in ("0", "-1", "nan", "Infinity", "abc", "0.999"):
            with self.assertRaises(ValueError):
                parse_ratio(value)

    def test_career_eligibility_and_complete_winning_rows(self):
        a = example("1", year=2023, seconds="115.24")
        b = example("2", year=2023, sport="outdoor")
        c = example("3", distance="1600", seconds="263.34", year=2024)
        d = example("4", year=2025, seconds="111.31")
        other = [example("5", athlete_id="002"), example("6", sport="outdoor", athlete_id="002")]
        valid = deduplicate([a, b, c, d, *other])
        eligible = filter_eligible(valid)
        self.assertEqual(eligible, [a, b, c, d])
        career, seasons = select_bests(eligible)
        self.assertEqual(career, [b, c])
        self.assertEqual(seasons, [])
        validate_bests(valid, eligible, career, seasons)
        for bad in ([a, c], [replace(b, competition_type="indoor"), c], [b, b], [b]):
            with self.assertRaises(ValueError):
                validate_bests(valid, eligible, bad, seasons)
        with self.assertRaises(ValueError):
            validate_bests(valid, eligible, career, [a, d, c])

    def test_separate_official_seasons(self):
        a = example("1", season="2023-2024-indoor")
        b = example("2", sport="outdoor", season="2024-outdoor", seconds="109.32")
        self.assertEqual(select_bests([a, b]), ([b], []))

    def test_distances_across_career_only(self):
        a = example("1", year=2023)
        b = example("2", distance="1600", year=2024)
        self.assertEqual(filter_eligible([a, b]), [a, b])
        self.assertFalse(filter_eligible([a, replace(b, distance_m=D("800.0"))]))
        self.assertFalse(filter_eligible([b, replace(a, distance_m=D("1609.344"))]))

    def test_duplicates_without_collapsing_rounds(self):
        a = example("2", round_name="Prelims")
        b = replace(a, result_id="1", time_s=D("110.8"))
        c = replace(a, result_id="3", round_name="Finals")
        self.assertEqual(deduplicate([a, b, c]), [b, c])

    def test_tie_quality_then_stable_order(self):
        a = example("1", date_source="meet_start")
        b = example("2", sex="unknown")
        c = example("3")
        d = example("4")
        for order in ([a, b, c, d], [d, c, b, a]):
            self.assertEqual(select_bests(order), ([c], []))

    def test_missing_day_is_not_invented_and_missing_season_is_not_a_group(self):
        a = example("1", day=None, date_source="multi_day", season="", sex="X")
        b = example("2", distance="1600")
        self.assertEqual(select_bests([a, b]), ([a, b], []))
        self.assertEqual(a.date_info(), ("2024", "year"))
        validate_bests([a, b], [a, b], [a, b], [])

    def test_pre_2000_or_unknown_year_and_invalid_data(self):
        for row in (example("1", year=1999), example("1", day=None, source_year=None, season=""),
                    example("1", sex="n/a"), example("1", sport="gym"),
                    example("1", competition_level="pro"), example("1", seconds="NaN"),
                    example("1", distance="-1"), example("1", athlete_id="")):
            with self.assertRaises(ValueError):
                deduplicate([row])

    def test_qualifying_periods_and_new_earlier_ids(self):
        a = example("1", distance="400")
        b = example("2")
        c = example("3", year=2025, seconds="100.00")
        d = example("4", year=2025, distance="1500")
        self.assertEqual(select_bests([a,b,c]), ([a,c], [a,b]))
        career, seasons = select_bests([a,b,c,d])
        self.assertEqual(career, [a,c,d])
        self.assertEqual(len(seasons), 4)
        mapping = assign_ids({}, [d,c,b,a], seasons)
        self.assertEqual(mapping["seasons"]["000001"], {"2024":"01", "2025":"02"})
        early = [example("5", year=2021), example("6", year=2021, distance="400")]
        new = [replace(r, athlete_id="000") for r in early]
        assign_ids(mapping, early + new, early + new)
        self.assertEqual(mapping["athletes"]["000"], "000002")
        self.assertEqual(mapping["seasons"]["000001"]["2021"], "03")
        self.assertEqual(mapping["seasons"]["000002"]["2021"], "01")
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as folder:
            path = Path(folder) / "sample.csv"
            write_csv(path, seasons, mapping, True)
            self.assertTrue(path.read_text().splitlines()[1].startswith("000001,01,F,"))

    def test_width_expands(self):
        rows = [example(str(i), year=2000+i, distance=d) for i in range(100) for d in ("400","800")]
        self.assertEqual(assign_ids({}, rows, rows)["seasons"]["000001"]["2099"], "100")
