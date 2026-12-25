"""Manually update the NRCD personal best exports. See README.md."""
from __future__ import annotations

import argparse
import csv
import logging
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from scripts.nrcd import read_nrcd
from scripts.nrcd_release import acquire, save_json, sha256
from scripts.utils import (
    update_area, publish, DEFAULT_RATIO, parse_ratio, track_only, CAREER, SEASON, assign_ids, identifiers, deduplicate, filter_eligible, number, require, select_bests, validate_bests, write_csv,
)


def describe(rows, seasonal=False):
    dates = [x.date_info()[0] for x in rows if x.date_info()[0]]
    precision = Counter(dict.fromkeys(("exact", "month", "year", "season", "unavailable"), 0))
    precision.update(x.date_info()[1] for x in rows)
    missing = dict.fromkeys(SEASON if seasonal else CAREER, 0)
    missing["date"] = precision["unavailable"]
    return {
        "rows": len(rows), "athletes": len({x.athlete_id for x in rows}),
        "unique_distances": len({x.distance_m for x in rows}),
        "earliest": min(dates, default=""), "latest": max(dates, default=""),
        "competition_type": Counter(x.competition_type for x in rows),
        "competition_level": Counter(x.competition_level for x in rows),
        "sex": Counter(x.sex for x in rows), "missing": missing,
        "precision": precision,
        "date_sources": Counter(x.date_source for x in rows),
    }


def breakdown(counts):
    return ", ".join(f"{k} {v:,}" for k, v in sorted(counts.items())) or "None"


def report(summary):
    raw, release = summary["raw"], summary["release"]
    valid, eligible = summary["valid"], summary["eligible"]
    career, season = summary["career"], summary["season"]
    lines = [
        "# National Running Club Database collection and validation",
        "",
        f"Collected {release['downloaded_at'][:10]} from [NRCD {release['version']}]"
        f"({release['release_url']}). Validated {summary['validated_on']}.",
        f"Original ZIP SHA-256 `{release['sha256']}`.",
        "",
        "**All automated collector validations passed.** No acquisition or processing errors "
        "in this run. See README.md for the impact of the ratio on seasonal coverage.",
        "",
        "## Coverage",
        "",
        f"NRCD contains {raw['results']:,} results, {raw['athletes']:,} athletes, "
        f"{raw['meets']:,} meets and {raw['event_definitions']} event definitions. "
        f"{raw['primary_athletes']:,} IDs lead a result and {raw['additional_relay_only_ids']:,} "
        "others appear only in additional relay slots.",
        f"The {raw['joined_rows']:,} joined rows correspond to {raw['joined_unique_results']:,} "
        "original results. Repeated joins supply flags only.",
        "",
        "| Stage | Rows | Athletes | Distances | Earliest known date | Latest known date |",
        "|---|---:|---:|---:|---|---|",
    ]
    for name, data in (("Valid after deduplication", valid), ("After career eligibility", eligible),
                       ("Career PBs", career), ("Season PBs", season)):
        lines.append(f"| {name} | {data['rows']:,} | {data['athletes']:,} | "
                     f"{data['unique_distances']} | {data['earliest']} | {data['latest']} |")
    lines += [
        "", "## Exclusions", "",
        "These counts are mutually exclusive and apply before career eligibility.", "",
        "| Reason | Results |", "|---|---:|",
    ]
    for reason, count in sorted(summary["exclusions"].items()):
        lines.append(f"| {reason.replace('_', ' ')} | {count:,} |")
    lines += [
        f"| Total | {sum(summary['exclusions'].values()):,} |",
        "",
        f"The two-distance and minimum ratio ({summary['settings']['min_distance_ratio']}) rules removed {valid['athletes'] - eligible['athletes']:,} athletes "
        f"and {valid['rows'] - eligible['rows']:,} results from the PB input. "
        "The raw archive still includes them.",
        f"Version 1.4 retained {summary['qualifying_seasons']:,} athlete-seasons and "
        f"excluded {summary['excluded_periods']:,} periods failing either rule among career qualifiers.",
        "", "## Counts by stage", "",
    ]
    for title, data in (("Valid results", valid), ("Eligible results", eligible),
                        ("Career PBs", career), ("Season PBs", season)):
        lines += [f"### {title}", ""]
        for key, label in (("competition_type", "Environment"), ("competition_level", "Level"),
                           ("sex", "Sex"), ("precision", "Date precision"), ("date_sources", "Date evidence"),
                           ("missing", "Missing cells")):
            lines.append(f"- {label} — {breakdown(data[key])}")
        lines.append("")
    lines += [
        "## Review and limitations", "",
        "Review counts may overlap. Retained means the result passed initial race checks before the track restriction. "
        "It can still fall outside the eligible pool or lose to a faster time.", "",
        "| Flag | Results |", "|---|---:|",
        *[f"| {k.replace('_', ' ')} | {v:,} |" for k, v in sorted(summary["flags"].items())],
        "",
        "- Coverage is limited to approved results in this release. Historical coverage before "
        "August 2023 is sparse. Athlete IDs can change across major releases.",
        "- Exact dates include documented meet proxies. Unresolved dates retain a shared "
        "month when the evidence agrees, otherwise the meet year.",
        "- Separate NRCD seasons follow the source headings, including December through the following "
        "spring for indoor. Career PBs combine indoor and outdoor track across seasons.",
        "- Published event distances take precedence over course estimates. No wind, timing, course "
        "or distance adjustments are applied. Unusual speed alone never causes exclusion.",
        "- Only indoor and outdoor track results contribute to eligibility or PBs. "
        "The sport table takes precedence over words in a meet name. See README.md for evidence, "
        "special formats and the Tar Heel two-race challenge.",
        "",
        "## Checks performed", "",
        "Verified archive checksum and ZIP integrity, source IDs and flags, event definitions, "
        "date and numeric formats, eligibility, duplicate keys, fastest full records and ties, "
        "season coverage, career consistency, and exact CSV read-back for every row.",
        "",
        "Supporting files in metadata/nrcd include summary.json, events.csv, "
        "review.csv, provenance.csv and ids.json. See README.md for definitions and attribution.",
        f"Derived from Karr, Darden and Pell, NRCD {release['version']} under "
        f"[CC BY 4.0]({release['license']}).",
    ]
    return "\n".join(lines) + "\n"


def write_audit(folder, audit, career, seasons):
    with (folder / "review.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["result_id", "meet_id", "event_id", "event_filter", "reason"])
        writer.writerows(sorted(audit.review))
    with (folder / "events.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["event_id", "event_label", "initial_classification", "rows"])
        for key, count in sorted(audit.events.items()):
            writer.writerow((*key, count))
    with (folder / "provenance.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["export", "line", "result_id", "date_source", "date_precision", "original_season", "competition_type"])
        for kind, rows in (("career", career), ("season", seasons)):
            writer.writerows((kind, line, row.result_id, row.date_source, row.date_info()[1], row.season, row.competition_type)
                             for line, row in enumerate(rows, 2))


def collect(root=ROOT, offline=False, ratio=DEFAULT_RATIO):
    root = Path(root).resolve()
    with update_area(root, "nrcd") as stage:
        return _collect(root, offline, ratio, stage)


def _collect(root, offline, ratio, stage):
    ratio = parse_ratio(ratio)
    archive, info = acquire(root, offline)
    logging.info("Processing %s (%s)", info["version"], info["commit"][:12])
    records, audit = read_nrcd(archive)
    track = track_only(records)
    audit.excluded["non_track"] = len(records) - len(track)
    valid = deduplicate(track)
    audit.excluded["duplicate_performance"] = len(track) - len(valid)
    audit.excluded.setdefault("invalid_time", 0)
    audit.excluded.setdefault("before_2000", 0)
    eligible = filter_eligible(valid, ratio)
    career, seasons = select_bests(eligible, ratio)
    require(career and len(valid) + audit.excluded.total() == audit.raw["results"],
            "Empty export or inconsistent result counts")
    validate_bests(valid, eligible, career, seasons, ratio)
    current = root / "metadata/nrcd"
    prior = json.loads((current / "summary.json").read_text()) if (current / "summary.json").exists() else {}
    visible = root / "exports/nrcd"
    for path in visible.glob("*.csv"):
        require(sha256(path) == prior.get("csv_sha256", {}).get(path.name),
                "Visible CSV changed. Preserve local edits before rebuilding.")
    if prior.get("specification") in {"1.2", "1.3", "1.4"}:
        require(sha256(current / "ids.json") == prior["mapping_sha256"], "ID mapping changed")
        mapping = json.loads((current / "ids.json").read_text())
        require(mapping["release"] == prior["release"]["version"], "Wrong identity map")
        require(mapping["release"].split(".")[0] == info["version"].split(".")[0],
                "Confirm NRCD identity continuity before processing a new major version")
    else:
        require(not prior and not (current / "ids.json").exists() and not (root / "reports/nrcd.md").exists(),
                "Missing active ID map")
        mapping = {}
    mapping["release"] = info["version"]
    assign_ids(mapping, eligible, seasons)
    for rows, seasonal in ((career, False), (seasons, True)):
        rows.sort(key=lambda r: (*identifiers(r, mapping, seasonal), r.distance_m))
    all_periods = {(r.athlete_id, r.season) for r in eligible if r.season}
    qualified = {(r.athlete_id, r.season) for r in seasons}
    summary = {
        "specification": "1.4", "release": info, "validated_on": date.today().isoformat(),
        "raw": audit.raw, "exclusions": audit.excluded, "flags": audit.flags,
        "valid": describe(valid), "eligible": describe(eligible),
        "career": describe(career), "season": describe(seasons, True),
        "excluded_periods": len(all_periods - qualified),
        "qualifying_seasons": len(qualified),
        "distances_m": [number(d) for d in sorted({r.distance_m for r in career})],
        "settings": {"environments": ["indoor", "outdoor"], "first_year": 2000, "minimum_distances": 2, "min_distance_ratio": str(ratio),
                     "season_rule": "NRCD sport seasons, indoor winters span December and spring",
                     "time_units": "s, M:SS, H:MM:SS with source fractions",
                     "distance": "declared event, metres", "adjustments": False},
    }
    meta = stage / "metadata"
    meta.mkdir()
    out = stage / "exports"
    out.mkdir(parents=True)
    save_json(meta / "ids.json", mapping)
    summary["mapping_sha256"] = sha256(meta / "ids.json")
    write_csv(out / "career_pbs.csv", career, mapping)
    write_csv(out / "season_pbs.csv", seasons, mapping, True)
    write_audit(meta, audit, career, seasons)
    summary["csv_sha256"] = {p.name: sha256(p) for p in out.glob("*.csv")}
    summary["validation"] = "passed"
    if prior and {**summary, "validated_on": prior["validated_on"]} == prior:
        summary["validated_on"] = prior["validated_on"]
    save_json(meta / "summary.json", summary)
    (stage / "report.md").write_text(report(summary), encoding="utf-8")
    publish(root, "nrcd", stage)
    logging.info("Validation passed. %s athletes, %s career PBs, %s season PBs.",
                 summary["eligible"]["athletes"], len(career), len(seasons))
    logging.info("Exports at %s. Report at %s.", root / "exports/nrcd", root / "reports/nrcd.md")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Rebuild from the local archive only")
    parser.add_argument("--min-distance-ratio", type=parse_ratio, default=DEFAULT_RATIO,
                        help="Minimum longest/shortest distance per career and season (default 1.5)")
    args = parser.parse_args()
    require(not (ROOT / "logs").is_symlink() and not (ROOT / "logs/nrcd.log").is_symlink(),
            "Use a physical log directory and file")
    (ROOT / "logs").mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler(ROOT / "logs/nrcd.log")])
    try:
        collect(offline=args.offline, ratio=args.min_distance_ratio)
    except Exception:
        logging.exception("NRCD update failed. See README.md for recovery.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
