"""NRCD-specific tests with synthetic fixtures, no web requests."""
import io
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from zipfile import ZipFile

from scripts.utils import publish, update_area, _swap_paths
from scripts.nrcd import Audit, RELAY_FIELDS, choose_date, definition, join_flags, nrcd_season, result_issue
from scripts.nrcd_release import API, acquire, fetch, inspect_zip


class SourceTests(unittest.TestCase):
    def test_seasons(self):
        for day in (date(2024, 12, 7), date(2025, 1, 25), date(2025, 3, 23)):
            self.assertEqual(nrcd_season(day, "indoor"), "2024-2025-indoor")
        for sport in ("xc", "road", "outdoor"):
            self.assertEqual(nrcd_season(date(2025, 4, 6), sport), "2025-" + sport)

    def test_dates(self):
        a, b, c = (date(2024, 4, i) for i in (6, 7, 8))
        self.assertEqual(choose_date(a, b, {b}), (b, "event"))
        self.assertEqual(choose_date(a, a, set()), (a, "single_day"))
        self.assertEqual(choose_date(a, None, None), (a, "meet_start"))
        self.assertEqual(choose_date(a, b, None), (None, "multi_day"))
        self.assertEqual(choose_date(a, b, {a, b}), (None, "conflicting_dates"))
        self.assertEqual(choose_date(a, b, {c}), (None, "conflicting_dates"))
        self.assertEqual(choose_date(b, a, set()), (None, "reversed_meet"))

    def test_definitions_and_other_flags(self):
        self.assertEqual(definition("7000m"), (7000, None))
        self.assertEqual(definition("4x220yd"), (None, "relay"))
        self.assertEqual(definition("110m Hurdles"), (None, "hurdles"))
        self.assertEqual(definition("Mystery 100m"), (None, "review_event"))
        row = dict.fromkeys(RELAY_FIELDS, "")
        row["event_type"] = ""
        for flags, reason in ((("Y", "N"), "race_walk"), (("N", "Y"), "review_special_format"),
                              (("N", "N"), None)):
            self.assertEqual(result_issue(row, "Mile", "College Relays", "outdoor", flags), reason)
        for field in RELAY_FIELDS:
            self.assertEqual(result_issue({**row, field: "1"}, "Mile", "Meet", "xc", ("N", "N")),
                             "relay_or_split")

    def test_ambiguous_and_combined_events(self):
        def check(detail="", name="Meet", event="100m", sport="outdoor"):
            row = {**dict.fromkeys(RELAY_FIELDS, ""), "event_type": detail}
            return result_issue(row, event, name, sport, ("N", "N"))
        for detail in ("Jeans 1600m", "Elimination Mile", "Backwards 100m"):
            self.assertEqual(check(detail), "review_special_format")
        self.assertEqual(check("Unknown format"), "review_event_type")
        self.assertEqual(check("Converted"), "unrecorded")
        self.assertEqual(check("Split"), "split")
        self.assertEqual(check(name="Mountain Trail Race"), "review_meet")
        self.assertEqual(check(name="Tar Heel Ten Miler", event="14 Mile"), "two_race_total")
        self.assertIsNone(check(name="Tar Heel Ten Miler", event="10 Mile"))
        self.assertIsNone(check("Hexathlon", event="200m"))
        self.assertIsNone(check(name="Chip Trails", sport="xc", event="6000m"))

    def test_join_multiplication_and_conflicting_flags(self):
        header = "result_id,athlete_id,meet_id,running_event_id,Racewalk,Jeans\n"
        for mark in ("Y", "N"):
            buf = io.BytesIO()
            with ZipFile(buf, "w") as z:
                z.writestr("fixture/joined.csv", header + "1,3,2,13,Y,N\n" + f"1,3,2,13,{mark},N\n")
            with ZipFile(buf) as z:
                if mark == "N":
                    with self.assertRaises(ValueError):
                        join_flags(z, Audit())
                else:
                    self.assertEqual(join_flags(z, Audit()), {"1": ("3", "2", "13", "Y", "N")})


class UpdateTests(unittest.TestCase):
    def test_transient_retry_with_pacing(self):
        retry = HTTPError(API, 429, "slow down", {"Retry-After": "5"}, None)
        opener = Mock(side_effect=[retry, io.BytesIO(b"OK")])
        waits = []
        with self.assertLogs(level="WARNING"):
            self.assertEqual(fetch(API, 20, opener, waits.append), b"OK")
        self.assertEqual(waits, [5])
        self.assertEqual(opener.call_count, 2)

    def test_denial_and_timeouts_are_bounded(self):
        for code in (401, 403, 404, 429, 503):
            error = HTTPError(API, code, "stop", {}, None)
            opener = Mock(side_effect=error)
            with patch("scripts.nrcd_release.logging.warning"), self.assertRaises(HTTPError):
                fetch(API, 100, opener, lambda delay: None)
            self.assertEqual(opener.call_count, 3 if code == 503 else 1)
        with self.assertRaises(ValueError):
            fetch(API, 1, lambda *args, **kwargs: io.BytesIO(b"too big"))

    def test_reject_unreviewed_license(self):
        buf = io.BytesIO()
        with ZipFile(buf, "w") as z:
            z.writestr("sample/DATASHEET.md", "Changed license")
        with self.assertRaisesRegex(ValueError, "terms"):
            inspect_zip(buf)

    def test_cache_reuse_and_corruption(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as folder:
            root = Path(folder)
            buf = io.BytesIO()
            with ZipFile(buf, "w") as z:
                z.comment = b"1" * 40
                z.writestr("x/DATASHEET.md", "CC BY 4.0 https://creativecommons.org/licenses/by/4.0/")
            payload = json.dumps(dict(tag_name="v9.9.9", id=10, draft=False, prerelease=False,
                                      published_at="2025-01-01", html_url="fixture",
                                      zipball_url=API + "/zipball/v9.9.9")).encode()
            with patch("scripts.nrcd_release.fetch", side_effect=[payload, buf.getvalue(), payload]) as get:
                path, info = acquire(root)
                self.assertEqual(acquire(root), (path, info))
                self.assertEqual(acquire(root, True), (path, info))
                self.assertEqual(get.call_count, 3)
            path.write_bytes(b"bad cache")
            with self.assertRaisesRegex(ValueError, "integrity"):
                acquire(root, True)

    def _install(self, root, mark):
        with update_area(root, "nrcd") as stage:
            (stage / "metadata").mkdir()
            (stage / "metadata/ids.json").write_text(mark)
            (stage / "exports").mkdir()
            for name in ("career_pbs.csv", "season_pbs.csv"):
                (stage / "exports" / name).write_text(mark)
            (stage / "report.md").write_text(mark)
            publish(root, "nrcd", stage)

    def _check(self, root, mark):
        for name in ("metadata/nrcd/ids.json", "reports/nrcd.md",
                     "exports/nrcd/career_pbs.csv", "exports/nrcd/season_pbs.csv"):
            path = root / name
            self.assertEqual(path.resolve(), path)
            self.assertEqual(path.read_text(), mark)
        self.assertEqual(list((root / "metadata/nrcd").iterdir()), [root / "metadata/nrcd/ids.json"])
        self.assertFalse((root / "metadata/.nrcd.update").exists())

    def test_repeated_and_changed_publication(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as folder:
            root = Path(folder).resolve()
            self._install(root, "old")
            with patch("scripts.utils._swap_paths", side_effect=AssertionError):
                self._install(root, "old")
            self._check(root, "old")
            self._install(root, "new")
            self._check(root, "new")

    def test_failed_export_swap_restores_metadata_and_report(self):
        def fail_pair(first, second):
            if first.name == "exports":
                raise OSError("interrupted")
            _swap_paths(first, second)

        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as folder:
            root = Path(folder).resolve()
            self._install(root, "old")
            with patch("scripts.utils._swap_paths", side_effect=fail_pair):
                with self.assertRaises(OSError):
                    self._install(root, "new")
            self._check(root, "old")

    def test_recover_on_next_start_after_interruption(self):
        def stop_after_swap(first, second):
            _swap_paths(first, second)
            raise KeyboardInterrupt

        with tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent) as folder:
            root = Path(folder).resolve()
            self._install(root, "old")
            # Simulate process loss with no finally block after the first exchange.
            with patch("scripts.utils._recover"), patch("scripts.utils._swap_paths", stop_after_swap):
                with self.assertRaises(KeyboardInterrupt):
                    self._install(root, "new")
            self.assertTrue((root / "metadata/.nrcd.update/pending.json").exists())
            with update_area(root, "nrcd"):
                self.assertEqual((root / "metadata/nrcd/ids.json").read_text(), "old")
            self._check(root, "old")
