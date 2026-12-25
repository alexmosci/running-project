# Project status · 2026-12-25

**Collection is paused.** Open the parent RunningProject directory in VS Code. Website development is separate in `website/`. Keep local data and identifiers out of website builds. The pause includes World Athletics expansion and any new sources.

The last full offline test run after relocation passed all 43 tests, including seven World Athletics tests. The December 25 handover checked the active exports, maps, provenance line coverage, NRCD archive and 29 World Athletics cache entries read-only. It did not rerun collectors or the full suite.

| Phase | State | Notes |
|---|---|---|
| A · Setup | Complete | Homebrew Python 3.13.18, isolated .venv, standard-library collectors |
| B · NRCD | Complete for cached release | v2.1.0. 143,868 results and 31,786 athletes. 7,183 qualified athletes, 21,015 career PBs and 23,497 seasonal PBs for 6,285 athletes across 10,072 qualifying seasons. Specification 1.4, track only, default ratio 1.5. 36 shared and NRCD tests |
| C · World Athletics | Browser-free pilot validated | [17 days in 15 meets](reports/world_athletics.md). 2,081 valid track results, 510 career PBs, 500 season PBs. Worldwide collection awaits approval |
| D · TFRRS | Pending | Establish permitted access before any collection |
| E · Athletic.net | Pending | Establish permitted access and data minimization before any collection |
| F · Final review | Pending | Requires all four sources |

The rebuild recovered 95 track career winners previously hidden by 90 cross-country and five road results. Environment is available in internal provenance only. The [collection and validation report](reports/nrcd.md) covers partial dates, persistent identifiers, official winter seasons, event exceptions and unusual times. The original archive remains local. Active metadata lives directly in `metadata/nrcd/`. Recovery files are temporary. There is no active collection blocker for NRCD.

Before rebuilding NRCD, preserve the historical verification section of its report. The collector currently rewrites the report without that section. Before scaling World Athletics, review memory use, calendar revisions and coverage. Keep later sources paused. Keep modeling, optimizers, calculators, public sites and scheduled jobs outside the data pipeline.
