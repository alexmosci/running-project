"""Bounded, direct HTTP World Athletics collection and offline reconstruction."""
import argparse
import csv
import json
import logging
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts.world_athletics_source import Access, Archive, SOURCE, PAGE_SIZE, digest
from scripts.world_athletics import parse
from scripts.utils import (assign_ids, deduplicate, filter_eligible, identifiers, number,
                           parse_ratio, publish, require, select_bests, track_only,
                           update_area, validate_bests, write_csv, DEFAULT_RATIO)

PILOT = [
    ("2000-01-01", "2000-12-31", 0, ["6951910"]),
    ("2012-01-01", "2012-12-31", 0, ["7033723"]),
    ("2024-05-18", "2024-05-18", 0, ["7205288", "7209287", "7209608"]),
    ("2024-05-18", "2024-05-18", 50, ["7211647"]),
    ("2024-12-14", "2024-12-14", 0, ["7216737"]),
    ("2025-05-17", "2025-05-17", 0, ["7224071", "7227062"]),
    ("2025-12-13", "2025-12-13", 0, ["7232116"]),
    ("2026-09-11", "2026-09-11", 0, ["7212925"]),
    ("2026-12-12", "2026-12-13", 0, ["7247054", "7247908", "7247079", "7239215"]),
]


def pilot(archive):
    pages = {}
    prior = set()
    for page in (1, 2):
        key, sha, data = archive.list_page(2026, page)
        ids = {r["athleteId"] for r in data["rows"]}
        require(len(ids) == 50 and not prior.intersection(ids), "Repeated annual results")
        prior.update(ids)
        pages[key] = sha
    seen = set()
    for start, end, offset, targets in PILOT:
        key, sha, data = archive.calendar(start, end, offset)
        ids = {r["Id"] for r in data["documents"]}
        require(len(ids) == len(data["documents"]) and not seen.intersection(ids),
                "Repeated competition page")
        seen.update(ids)
        pages[key] = sha
        while not set(targets) <= ids and offset + PAGE_SIZE < data["count"]:
            offset += PAGE_SIZE
            key, sha, data = archive.calendar(start, end, offset)
            more = {d["Id"] for d in data["documents"]}
            require(not seen.intersection(more), "Repeated calendar page")
            seen.update(more)
            ids.update(more)
            pages[key] = sha
        require(set(targets) <= ids, f"Calendar changed on {start}. Check {set(targets)-ids}")
        for meet in targets:
            days = ("1", "2", "3") if meet == "7212925" else ("1",)
            for day in days:
                key, sha, result = archive.meet(meet, day)
                pages[key] = sha
    return pages


def window(db, start, end):
    require(date(2000, 1, 1) <= start <= end <= date.today(), "Invalid calendar window")
    pages, docs = {}, {}
    total = None
    offset = 0
    while total is None or offset < total:
        key, sha, page = db.calendar(start, end, offset)
        if total is None:
            total = page["count"]
        require(total == page["count"], "Calendar shifted. Refresh this window.")
        for doc in page["documents"]:
            require(doc["Id"] not in docs, "Duplicate meet across calendar pages")
            docs[doc["Id"]] = doc
        pages[key] = sha
        offset += PAGE_SIZE
    require(len(docs) == total, "Calendar count mismatch")
    for meet, doc in sorted(docs.items()):
        if not any(c["Label"] == "Track and Field" for c in doc["CompetitionDisciplineCategories"]):
            continue
        key, sha, first = db.meet(meet)
        pages[key] = sha
        options = first["dayOptions"]
        require(options and str(options[0]["value"]) == "1", "Review day selector")
        for option in options[1:]:
            key, sha, data = db.meet(meet, str(option["value"]))
            require(data["dayOptions"] == options, "Changed meet schedule")
            pages[key] = sha
    return pages


def build(stage, pages, mapping, ratio):
    raw, source, info = parse(pages)
    valid = deduplicate(track_only(raw))
    eligible = filter_eligible(valid, ratio)
    career, seasons = select_bests(eligible, ratio)
    validate_bests(valid, eligible, career, seasons, ratio)
    require(career, "No career qualifiers. Cached inputs preserved.")
    assign_ids(mapping, eligible, seasons)
    meta, out = stage / "metadata", stage / "exports"
    meta.mkdir()
    out.mkdir()
    (meta / "ids.json").write_text(json.dumps(mapping, sort_keys=True)+"\n")
    with (meta / "provenance.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow("export line athlete_source_id result_locator day season environment page discipline_id event round heat mark wind".split())
        for scope, records, seasonal in (("career", career, False), ("season", seasons, True)):
            records.sort(key=lambda r: (*identifiers(r, mapping, seasonal), r.distance_m))
            write_csv(out / f"{scope}_pbs.csv", records, mapping, seasonal)
            for line, r in enumerate(records, 2):
                writer.writerow([scope, line, r.athlete_id, r.result_id, r.day, r.season,
                                 r.competition_type, *source[r.result_id]])
    info.update(specification="1.4", ratio=str(ratio), valid=len(valid), duplicates=len(raw)-len(valid),
                valid_athletes=len({r.athlete_id for r in valid}),
                career=len(career), athletes=len({r.athlete_id for r in career}),
                season=len(seasons), season_athletes=len({r.athlete_id for r in seasons}),
                periods=len({(r.athlete_id,r.season) for r in seasons}),
                environments=Counter(r.competition_type for r in valid),
                levels=Counter(r.competition_level for r in valid),
                years=Counter(str(r.day.year) for r in valid),
                distances=[number(d) for d in sorted({r.distance_m for r in valid})],
                best_distances=[number(d) for d in sorted({r.distance_m for r in career})],
                files={p.name:digest(p.read_bytes()) for folder in (meta,out) for p in folder.iterdir()})
    return info


def report(x):
    def breakdown(values):
        return ", ".join(f"{k} ({v:,})" for k,v in sorted(values.items()))
    return f"""# World Athletics collection and validation · Version 1.4

**Partial coverage.** These are observed best marks in {x['meets']} competitions across {x['days']} selected meet days. Lifetime and full season coverage are unknown. The [manifest](../metadata/world_athletics/summary.json) identifies the exact input pages.

| Stage | Rows | Distinct athlete IDs |
|---|---:|---:|
| Meet entries across disciplines, including teams and non-finishes | {x['raw_rows']} | {x['raw_ids']} individual IDs |
| Valid track finishes | {x['valid']} | {x['valid_athletes']} |
| Career PBs | {x['career']} | {x['athletes']} |
| Seasonal PBs across {x['periods']} athlete-seasons | {x['season']} | {x['season_athletes']} |

- Valid finishes by year — {breakdown(x['years'])}
- Valid distances in metres — {', '.join(x['distances'])}
- Career PB distances in metres — {', '.join(x['best_distances'])}
- Track environments — {breakdown(x['environments'])}
- Competition levels — {breakdown(x['levels'])}
- Excluded entries — {breakdown(x['exclusions'])}
- Duplicate finishes removed — {x['duplicates']}

## December 15, 2026 pilot verification

The browser-free pilot saved 10 calendar pages, 17 meet days and two annual list pages. It sampled 11 countries, one day of the Sydney Games, three editions of the Spokane Invitational and all three days of [Budapest](https://www.worldathletics.org/en/competitions/calendar-results/results/7212925) on September 11–13, 2026. Annual pages 1 and 2 contained 100 different IDs. Page 2 began at rank 50 because of ties. The competition calendar had changed since the earlier investigation. After stopping on a missing meet ID, the collector reused 24 responses and found Spokane on the next page.

Direct source checks of [Spokane](https://www.worldathletics.org/en/competitions/calendar-results/results/7216737), [Shanghai](https://www.worldathletics.org/en/competitions/calendar-results/results/7033723) and Budapest day 2 matched all 878 entries by discipline, ID and mark. All 856 supplied profile links agreed with the IDs. A Spokane mile of 4:08.77 became 248.77 seconds at 1609.344 m. One runner retained 60, 200 and 400 m marks, including the intermediate 200 m. The 53 invalid marks were 25 DNF, 15 DQ and 13 DNS.

Independent checks from cached source fields covered every exported winner and date. At 1.5, four careers and one athlete-year qualified at equality. Sixteen careers and four athlete-years retained intermediate distances. This pilot sampled meets deliberately. Its observed marks and qualification rates cannot establish global coverage.

## Scale and limits

The earlier calendar count was 36,004 competitions across all disciplines. Of 418 calendar entries sampled, 334 were track and field and spanned 519 calendar days. One request per day plus 721 calendar pages gives roughly 45,400 requests and 50.5 hours at four-second spacing. Actual competition days, retries, date windows and missing historical meets will change that figure. The sample included large championships. Allow roughly 1 GB of persistent storage, with several GB free for staging and growth. These estimates exclude supplemental athlete histories and annual lists. The current implementation loads all active pages and records in memory. Validate memory use and handle revisions across windows before a global run.

## Acquisition and checks

The public results calendar supplies competition IDs and indoor flags. The first day comes from the competition page and subsequent days use the same site's read-only day selection POST. The collector checks page counts, meeting identity, selected day, date bounds, discipline codes and units. Short track alone does not establish indoor status. A profile link, when supplied, must agree with the numeric athlete ID. Names play no role. Only the Sydney Olympics and World Athletics Ultimate Championship have explicit elite assignments here. Other levels remain unknown.

The [pilot](../scripts/collect_world_athletics.py) compares two 50-row annual list pages separately. The 2026 women's 60 m list has a time cutoff, electronic timing, wind restrictions and a best-per-athlete default. Its environment field can disagree with an indoor venue. These diagnostics do not enter PBs. Earlier calendar coverage is especially sparse. Calendar entries may omit local races, slower results or entire events. Athlete histories and supplemental lists have not been merged.

Calendar year is the fallback because the meet rows supply a day without an official period. Careers and athlete-years independently require two distinct distances and a longest/shortest ratio of at least {x['ratio']}. All intermediate distances remain. Validation checks complete winning rows, ties, distinct keys, season versus career consistency and CSV read-back.

The SQLite archive retains original race fields and source receipt hashes, excluding birth information and athlete names. [Provenance](../metadata/world_athletics/provenance.csv) maps each export line to a source athlete ID, meet/day and page-local row locator. Locators can change when results are revised. See the [README](../README.md) for access, restart and coverage details.
"""


def collect(root, args):
    with update_area(root, SOURCE) as stage:
        meta, out = root / "metadata" / SOURCE, root / "exports" / SOURCE
        prior = {}
        mapping = {}
        if (meta/"summary.json").exists():
            prior = json.loads((meta/"summary.json").read_text())
            for name, expected in prior["files"].items():
                folder = out if name.endswith("_pbs.csv") else meta
                require(digest((folder/name).read_bytes()) == expected, f"Modified {name}")
            mapping = json.loads((meta/"ids.json").read_text())
        else:
            require(not (meta/"ids.json").exists() and not any(out.glob("*.csv")),
                    "Missing manifest. Preserve ID maps.")
        manifest = prior.get("pages", {})
        access = None if args.offline else Access(args.max_requests, args.delay)
        with Archive(root, access, args.refresh_since) as db:
            if args.pilot:
                manifest.update(pilot(db))
            elif args.start:
                manifest.update(window(db, args.start, args.end))
            require(manifest, "No completed inputs. Resume collection first.")
            pages = {k:db.load(k, h) for k,h in manifest.items()}
        info = build(stage, pages, mapping, args.min_distance_ratio)
        info["pages"] = manifest
        (stage/"metadata/summary.json").write_text(json.dumps(info, indent=2, sort_keys=True)+"\n")
        (stage/"report.md").write_text(report(info))
        publish(root, SOURCE, stage)
        print("HTTP requests", access.requests if access else 0)
        print(json.dumps({k:v for k,v in info.items() if k not in ("pages","files")}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--offline", action="store_true")
    mode.add_argument("--pilot", action="store_true")
    mode.add_argument("--start", type=date.fromisoformat, help="Extend coverage by competition window")
    parser.add_argument("--end", type=date.fromisoformat)
    parser.add_argument("--refresh-since", help="Recheck selected inputs fetched before this UTC date")
    parser.add_argument("--max-requests", type=int, default=32)
    parser.add_argument("--delay", type=float, default=4)
    parser.add_argument("--min-distance-ratio", type=parse_ratio, default=DEFAULT_RATIO)
    args = parser.parse_args()
    if bool(args.start) != bool(args.end) or args.offline and args.refresh_since:
        parser.error("Use --start with --end. Refresh requires online mode.")
    if args.refresh_since:
        require(date.fromisoformat(args.refresh_since) <= date.today(), "Future refresh date")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    collect(ROOT, args)


if __name__ == "__main__":
    main()
