# Running project

This project studies how performances at different running distances relate to one another. The browser tools are development prototypes. The final research model is still under development.

## Components

- [Website](website/README.md) contains the Race Time Calculator, Distance Medley Relay calculator, Methodology and About. Open the site from the repository’s **Settings → Pages** link when deployed. The relay is at `#/dmr`.
- [Data](data/README.md) contains the Version 1.4 track processing pipeline and offline tests. Collection is paused. See [status](data/STATUS.md) for release and pilot coverage.
- Mathematical research may be added separately after review. Neither calculator loads research records.

The current two-point power law uses the first two races for each runner. Extra races stay in memory for editing. The relay compares all 24 assignments to 1200, 400, 800 and 1600 metres using unrounded times. These estimates have no validated accuracy for this project. Exchanges, rolling starts and tactics are outside the calculation.

## Local development

From the repository root with Node.js 24 and npm on your path, run the following commands. Use `npm ci` on a fresh checkout or to reinstall locked dependencies. It replaces the current node_modules directory.

```sh
cd website
npm ci
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open http://127.0.0.1:5173/ and stop with Control-C. See the [website instructions](website/README.md) for the optional local runtime and production preview. No data setup is required.

## Reviewing and publishing changes

Run `npm test` and `npm run build` in website. Build includes TypeScript checking. Check both calculators, direct page links and appearance modes locally. For data changes run `.venv/bin/python -m unittest discover -s tests` from data after local setup. Some checks require authorized local inputs.

Review the diff and stage only intended files. Local edits and commits stay local until pushed. After approval, push main. [The Pages workflow](.github/workflows/deploy.yml) uses Node 24, installs locked dependencies, runs tests and the checked build, then deploys only website/dist. A manual run also requires main. Review the run under Actions. If a release needs reverting, use a reviewed revert commit and rerun checks before pushing.

## Data access and rights

Original archives, responses, reports, progress, identity maps, provenance and derived exports are excluded. Paths to these in the data documentation refer to local files. The [NRCD release](https://github.com/National-Running-Club-Database/national_running_club_database_public_dataset/releases/tag/v2.1.0) has separate attribution and [CC BY 4.0 terms](https://creativecommons.org/licenses/by/4.0/). See [source credits and processing changes](data/README.md#attribution-and-use). World Athletics access was limited to authorized collection. No permission to redistribute its records is assumed. TFRRS and Athletic.net are pending separate review. Obtain your own authorization before any collection.

No open-source license has been chosen for the original work. Third-party terms remain in effect. The website build includes React runtime notices in THIRD-PARTY-NOTICES.txt and the Barlow Condensed and IBM Plex Sans font licenses under licenses/.
