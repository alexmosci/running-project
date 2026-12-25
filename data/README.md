# RunningProject data collection

The data collection pipeline creates long-format personal best (PB) files from permitted indoor and outdoor track results since January 1, 2000. Each source stays separate. The National Running Club Database (NRCD) is complete. World Athletics has a bounded [pilot](reports/world_athletics.md). This project currently covers acquisition, cleaning, validation and export.

Reports, exports, source archives and identity maps referenced here are local only. These instructions do not grant collection or redistribution rights. Collection remains paused.

## Open the project and CSVs

Open `~/Desktop/RunningProject` in VS Code. Run the commands below from `data/` using its own Python environment. In Finder use Go → Go to Folder (Shift-Command-G) and enter `~/Desktop/RunningProject/data/exports/nrcd`. This is the ordinary folder for the current pair.

From any working directory, rebuild NRCD offline with this command.

    ~/Desktop/RunningProject/data/.venv/bin/python ~/Desktop/RunningProject/data/scripts/collect_nrcd.py --offline

## Run NRCD locally

From a macOS terminal, check for new releases and rebuild both files with the following commands.

```sh
cd ~/Desktop/RunningProject/data
.venv/bin/python scripts/collect_nrcd.py
```

To rebuild without a network connection, use the active cached ZIP. Run the tests after collecting a release.

```sh
.venv/bin/python scripts/collect_nrcd.py --offline
.venv/bin/python -m unittest discover -s tests -v
```

The project uses Homebrew Python 3.13 and the standard library, including unittest. No packages, database server, account, keys or subscriptions are needed. For a fresh copy, set up the environment once in the data directory.

```sh
python3.13 --version
test -d .venv || python3.13 -m venv .venv
.venv/bin/python --version
.venv/bin/python -m pip install -r requirements.txt
```

The normal command makes one request to the [official latest release](https://github.com/National-Running-Club-Database/national_running_club_database_public_dataset/releases/latest). It downloads the GitHub ZIP only for a new release, checks it locally, then processes the entire snapshot. There is no scheduling or scraping. Each request has a 45-second socket timeout and at most three attempts. A denial stops the run. The compressed archive limit is 128 MiB. A failed transfer leaves the previous release untouched. The current 4.6 MB archive is small enough to retry as a whole.

## World Athletics pilot

Use the virtual environment in `data/`. The standard library handles all acquisition. No browser, extra package, Codex session or account is required. Use only within the granted collection scope and applicable limits. See the [calendar](https://www.worldathletics.org/en/competitions/calendar-results/index) and [season lists](https://www.worldathletics.org/en/stats/top-lists).

```sh
cd ~/Desktop/RunningProject/data
.venv/bin/python scripts/collect_world_athletics.py --pilot --delay 4 --max-requests 32
.venv/bin/python scripts/collect_world_athletics.py --offline
.venv/bin/python -m unittest discover -s tests
```

Press Ctrl+C once and wait for the prompt. Run the identical command to resume. SQLite commits each validated response under `raw_data/world_athletics/results.sqlite3`. The serial budget includes retries. When exhausted, rerun to continue. The offline command uses the last published manifest and leaves incomplete acquisitions available for resume. Preserve `metadata/world_athletics/ids.json`, the source database and any pending recovery directory. The default ratio is 1.5. Use `--min-distance-ratio` to change it.

After approval, extend by a fixed competition date window. The example below is for a single week. Run the first command to add missing pages. For a deliberate refresh, use the second with a UTC cutoff and keep that cutoff fixed through retries. Only receipts older than that date are requested again.

```sh
.venv/bin/python scripts/collect_world_athletics.py --start 2025-01-01 --end 2025-01-07 --delay 4 --max-requests 250
.venv/bin/python scripts/collect_world_athletics.py --start 2025-01-01 --end 2025-01-07 --refresh-since 2026-12-15 --delay 4 --max-requests 250
```

Calendar and first-day requests use GET. Later days and the two diagnostic list pages use the site's read-only POST controls. Their action identifiers can change with deployments. Stop on denial, rate limiting, changed schemas, day mismatches or calendar drift and inspect the response before resuming. Date windows add to the existing manifest. Refreshes replace matching keys but cannot automatically retract removed meets or days. The collector still builds the entire active dataset in memory. The [report](reports/world_athletics.md) explains the scale checks needed before worldwide use.

## Folder guide and Version 1.4 exports

Open **[exports/nrcd](exports/nrcd)** for the two deliverables. See the [NRCD collection and validation report](reports/nrcd.md) for current counts, independent verification, limitations and historical checks. You only need the commands above to rebuild. The [World Athletics exports](exports/world_athletics) cover the pilot sample only.

| Folder | Purpose |
|---|---|
| exports/ | Final CSVs by source. Each completed source has a regular folder with two current CSVs |
| reports/ | One comprehensive collection and validation report per source unless a separate report is genuinely necessary |
| scripts/ | Source collectors, adapters and shared processing |
| raw_data/ | NRCD release archive and World Athletics SQLite source records. Keep for offline rebuilds |
| metadata/nrcd/ | Active metadata files, including both ID maps and provenance |
| tests/ | Synthetic cases and an independent raw ZIP check |
| logs/ | Local collector messages and failures |
| .venv/ | Isolated Python 3.13. Python creates __pycache__ folders automatically |

In metadata/nrcd, ids.json stores both persistent ID maps. provenance.csv links each output line to its winning result, original season, competition type, date evidence and precision. events.csv records event classifications, review.csv lists flagged results and summary.json records validation counts and checksums. The collector verifies the regular CSVs, metadata and reports/nrcd.md against the staged files. Keep the entire project together when moving it. Only the Python environment depends on the system Python installation. AGENTS.md contains the project specification, STATUS.md tracks progress and requirements.txt records dependencies.

### Columns and eligibility

    career_pbs.csv
    athlete_id,sex,competition_level,distance_m,time_s,date

    season_pbs.csv
    athlete_id,season_id,sex,competition_level,distance_m,time_s,date

Import both identifiers and dates as text. The first export assigns six-digit IDs in lexical order of qualifying original athlete IDs. The same athlete keeps that ID in both files. Within each athlete, qualifying official seasons start at 01 in order of earliest observed meet start, with the label breaking simultaneous starts. Later additions use the next number even for earlier historical periods. Width grows past 99. Preserve the maps between runs. Major release changes stop the update for identity review because pseudonyms can change. Each source has independent mappings.

Sex uses the source category. Level describes the competition population, normally collegiate for NRCD. Competition type comes from the meet sport and remains internal. Distance and finish time are decimal metres and unadjusted seconds. No age data is processed. Calendar dates retain the most reliable available precision. Partial dates are text.

Deduplicate by original athlete, meet, distance, round and time. Each career and each official athlete-season must independently have at least two different distances and a longest distance at least 1.5 times the shortest by default. Equality qualifies. Keep every PB in qualifying groups, including intermediate distances. Only valid indoor and outdoor track races count. Career winners combine both environments. NRCD indoor and outdoor seasons stay separate. Rebuilding from original results recovers track marks previously beaten by XC or road times. Original records remain intact. Athlete and season IDs remain reserved when a group is excluded, so gaps are expected. Keep the fastest entire row per athlete and distance, adding only the original period for seasonal selection. The career winner can come from an excluded season. Ties prefer event dates, single-day meets, lone meet starts, then unresolved dates. Prefer fewer unknown categories, known season, earlier exact day and finally the smaller source result ID as text. See AGENTS.md for the shared rules.

### Changing the distance ratio offline

From the project directory, run one of the following commands. Each replaces the active pair after validation. Omitting the flag always restores the default 1.5. A ratio of 1 still requires two distinct track distances. The threshold must be finite and at least 1.

    .venv/bin/python scripts/collect_nrcd.py --offline
    .venv/bin/python scripts/collect_nrcd.py --offline --min-distance-ratio 1.75

**Coverage limitation.** Track-only eligibility excludes athletes who need XC or road marks to qualify. See the [historical checks](reports/nrcd.md#historical-checks) for the earlier mixed-sport selection bias. Version 1.4 excludes all non-track performances before measuring distance separation.

### NRCD interpretation

- **Original tables.** The v2.1.0 result table has 143,868 unique result IDs. The joined table has 180,767 rows because of repeated matches. Only its result-level flags are used after checking all copies for agreement. Nine walks share the ordinary Mile event name. Athlete gender comes from athlete.csv, independent of course-detail gender. Source IDs are mapped only within the same identity namespace.
- **Events.** Accept declared flat distances including nonstandard events. Exclude field events, hurdles, steeplechase, race walking, relays, teammate entries, splits, totals and invalid times. Timed flat component races in the hexathlon and heptathlon are kept and flagged. There are no automatic hand-timing, wind, distance, weather or terrain adjustments. The source has no dedicated finish-status column. Unexpected event descriptors are held for review.
- **Ambiguity.** Withhold 39 Jeans 1600m, 8 Backwards 100m and 8 Elimination Mile entries because the formats or completed distances are uncertain. The [Capital Relays organizer](https://americanclubxctf.wixsite.com/running/capital-relays) distinguishes the jeans event from the normal 1600 m. A single 8000 m time recorded as 3754.00 is held as ambiguous. Do not insert a colon or assume a clock unit for an anomalous long plain number. The 11 Tar Heel 14 Mile results are [two separately started races](https://tarheel10miler.com/double-down-challenge/), so their totals are excluded. Independently recorded constituent races remain eligible.
- **Courses.** The published distance in running_event.csv defines the event. Exact mile and yard conversions use 1609.344 and 0.9144 metres. Half marathons use 21097.5 m and marathons use 42195 m. Course length estimates vary in units and reliability. They are preserved and flagged, never substituted for the official event distance. Physical XC course lengths may differ. [Chip Trails](https://www.nationalrunningclubdatabase.com/meets/379) and [Charlotte McAlpine](https://www.nationalrunningclubdatabase.com/meets/43) are NRCD cross-country series and remain flagged as such. [NIRCA lists the latter as a championship qualifier](https://clubrunning.org/races/race_info.php?race=1137). The [AC Training Open](https://www.palatinepack.com/resultsarchive2026track) is a track meet. Unrecognized trail or training formats go to review.
- **Seasons.** The ZIP has sport IDs and dates but no season field. NRCD shows distinct season headings for indoor, outdoor, XC and road. Its [season windows](https://www.nationalrunningclubdatabase.com/power_rankings?gender=women&sport=indoor&year=2026) and [December winter board](https://www.nationalrunningclubdatabase.com/power_rankings?gender=men&sport=indoor&team=88&week=2026-12-07&year=2027) confirm the winter rollover. All indoor meets in this release occur in December or January through March. December belongs to the winter ending the next year. Other official headings use their calendar year and sport. No ranking cutoff or adjusted performance is imported. When meet titles and sport disagree, the published sport ID governs and the row is flagged.
- **Dates.** Match course_details by meet, event, athlete category, exact event type and ordinary running discipline. Use a unique event date within meet bounds. Otherwise use a single-day date or a lone meet start if there is no end date and no conflicting evidence. For unresolved days, retain YYYY-MM when all available meet and event dates agree on the month. Otherwise use the reliable meet year. If only a season is known, use its designated year or ending year. Leave missing dates blank. The exact precision count includes meet proxies, which are separately identified in provenance.
- **Review.** Flag average speeds below 2.2 or above 10.5 m/s for inspection only. These broad checks identify possible transcription errors. No cutoff excludes a slow or fast runner. The independent test for v2.1.0 recomputes every winning row from the ZIP using integer hundredths. It skips on future releases until their IDs and exceptions have been checked.

## Safe manual updates and limitations

Each source has one active pair, one physical metadata directory and one report. The collector resolves its own physical location independently of the working directory. Store active metadata directly in `metadata/<source>/` for every source. Keep original downloads, necessary provenance and persistent athlete and season ID maps. Do not create `current/` or `runs/` subdirectories, permanent historical snapshots or redundant backups.

On macOS, one collector at a time stages changes in `metadata/.nrcd.update/`. Identical files stay in place. The collector exchanges the CSV directory as a unit and keeps the old files until metadata, report and exports verify. Wait for completion before reading across folders. A failed exchange rolls back. After a forced stop, leave `metadata/.nrcd.update/` intact and rerun the offline command before using the dataset. The collector restores pending changes before reading IDs, then cleans up staging. If recovery reports a conflict, preserve the folder and inspect the log before making changes. Keep personal edits outside the managed output folders.

If an update fails, read `logs/nrcd.log`. Fix connectivity or wait for a requested rate-limit delay before rerunning. The offline command uses the last published archive. Keep corrupt or changed archives separate for inspection and re-fetch from the official source after review. Schema, license, identifier, flag and integrity failures need investigation. No stale cache is silently presented as a successful online update.

PBs cover approved results available in that release, with sparser records before August 2023. The earliest date in the full v2.1.0 archive is November 15, 2003 and the latest is July 25, 2026. No 2000–2002 results are supplied. Recent competitions may be missing until another release. Pseudonymous IDs can change across major releases, so the collector always rebuilds from one complete release. Do not identify athletes, publish files or combine identities across sources.

## Attribution and use

Karr, J., Darden, B., and Pell, N. (2026). [National Running Club Database public anonymized dataset, v2.1.0](https://github.com/National-Running-Club-Database/national_running_club_database_public_dataset/releases/tag/v2.1.0). The [release datasheet](https://github.com/National-Running-Club-Database/national_running_club_database_public_dataset/blob/v2.1.0/DATASHEET.md) specifies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The [source README](https://github.com/National-Running-Club-Database/national_running_club_database_public_dataset/blob/v2.1.0/README.md) requests research and analysis use and appropriate citation. See also Karr et al. (2026), [NRCD paper](https://arxiv.org/abs/2608.14776). The local derivative filters events and athletes, normalizes fields and selects PBs. No endorsement is implied.

See [STATUS.md](STATUS.md) for the review checkpoint and pending sources. Worldwide collection awaits approval.
