# RunningProject data collection rules

Work locally in this directory. Use Homebrew Python 3.13 to create .venv and run commands with .venv/bin/python. Keep dependencies in requirements.txt. No paid services, global changes, background jobs, publication or external messages. Run tests and real-data checks before reporting successful work. Keep README.md and STATUS.md current.

## Scope and permissions

- Only acquire, clean, standardize, validate and export individual running results from 2000 onward. No prediction models, statistical comparisons, optimizers, websites or other sports.
- NRCD is complete. World Athletics is at the pilot stage. Wait for approval before worldwide collection. TFRRS and Athletic.net remain pending. Investigate authorization and data rights separately for each. Use official bulk data first. Never infer bulk permission from an account, bypass protections, request secrets in chat, or assume an endpoint or schema. Preserve permitted originals and provenance locally, including timing and wind if supplied. Avoid identifiers beyond what is needed. No re-identification or matching across releases or sources.
- Treat each source independently. NRCD publishes complete snapshots with release-specific athlete IDs. Keep IDs as text, rebuild from one release and never append snapshots.
- Include all populations, categories, wind and timing methods, distances and both track environments. Exclude obstacles, walks, relays and splits, field marks, combined totals, training, estimates, predictions, conversions, trail-specific races, ultras and invalid results. Check actual event definitions, flags and statuses. Document ambiguity for review. Do not silently remove unusual times or add ability cutoffs.

## Project specification 1.4 for all sources

The two primary exports per source have exactly these ordered headers.

    career_pbs.csv
    athlete_id,sex,competition_level,distance_m,time_s,date

    season_pbs.csv
    athlete_id,season_id,sex,competition_level,distance_m,time_s,date

Do not collect, estimate or process ages or age categories. Preserve original archives. Use source evidence for M, F, X or unknown, level middle_school, high_school, collegiate, open, elite, masters or unknown, and internally recorded environment. Only indoor and outdoor track qualify. Exclude XC, road, trails, unknown and all other environments from eligibility and selection. Never export competition type in the primary CSVs. Preserve exact metres and seconds with Decimal, including mile versus 1600 m. No time corrections or synthetic production data.

Validate and deduplicate races without collapsing rounds. For every source use the shared filter_eligible, select_bests and validate_bests functions with the same configurable Decimal ratio (default 1.5). Independently require at least two distinct normalized distances and longest >= ratio × shortest for each career and official athlete-season. Keep all distances in qualifying groups, including intermediate PBs. Preserve IDs across threshold changes, allowing gaps. Preserve all raw results. Apply shared track_only after validation and normalization and before deduplication or qualification. Always rebuild from source performances so faster non-track marks cannot hide track winners. Combine indoor and outdoor career marks and keep the winning environment in provenance. Keep every distance of a qualifying career even if its season fails. Choose entire fastest rows per athlete and distance, adding only the official season to the seasonal key. Use calendar year if no official season. Preserve NRCD periods including cross-year winters. Break ties by date reliability, metadata completeness, known season, earliest day and stable source ID. Check career winners against full histories and verify they are never slower than any exported seasonal best.

Maintain a persistent per-source map of original IDs to sequential six-digit text IDs shared by both exports. Assign initial IDs deterministically. Number qualifying official periods chronologically per athlete from 01, expanding past 99. Append new IDs including backfilled periods. Never renumber or recycle. Preserve original period and date evidence internally. Check anonymous ID continuity before carrying mappings across potentially incompatible releases.

Use the most reliable YYYY-MM-DD, YYYY-MM or YYYY, then designated season year or ending year, then blank. Track exact, month, year, season-derived and unavailable provenance separately. No invented date parts. Exclude uncertain historical eligibility.

Validate formatting, uniqueness, identity consistency, eligibility, complete winning metadata and repeatability before publication. Preserve the previous valid files on failure. Maintain one comprehensive collection and validation report per source in reports/<source>.md. Include independent findings and limitations, distinguish historical checks from current validation, and preserve useful manual findings when refreshing the report. Create a separate report only when genuinely necessary. See README.md for NRCD decisions.

## Permanent project organization

Apply these rules to NRCD, World Athletics, TFRRS, Athletic.net and every future source.

- Keep all data collection files physically inside the authoritative data directory (currently ~/Desktop/RunningProject/data), including scripts, tests, documentation, logs, data, provenance, reports and recovery files. Use ordinary files and directories. Never rely on aliases, links, external temporary storage or a second project copy. Standard Python environment links and operating system resources are the only necessary exceptions.
- Resolve the data directory from the physical script location using Path(__file__).resolve().parents[1] for collectors in scripts/. Derive paths from that directory regardless of the working directory. Keep scripts/ and tests/ shared.
- Preserve originals and manifests in raw_data/<source>/<release>/. Maintain one authoritative CSV pair in exports/<source>/, one set of active metadata files directly in metadata/<source>/ including persistent athlete and season ID maps and necessary provenance, and a regular report in reports/<source>.md. Never reset mappings during regeneration.
- Use the shared update_area and publish functions. Serialize updates, validate before publication, replace the CSV pair together and verify the installed files. Restore the previous consistent set on failure. Retain recovery information across interruption and recover before reading active data.
- Do not create current/ or runs/ subdirectories, permanent historical snapshots or redundant backups. Skip identical writes. Keep temporary recovery files outside the active source directory and inside the project.
- Allow temporary extra files inside the project for staging, verification and rollback. Automatically clean up collector and test files as soon as they are unnecessary. Preserve pending recovery files until the update or rollback has been verified.
