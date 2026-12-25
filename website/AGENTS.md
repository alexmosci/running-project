# Website instructions

## Scope and boundaries

- Work in this physical website directory under RunningProject. Keep dependencies, tooling, build output and temporary checks here. Prefer relative paths, ordinary files and a single source of truth. Remove disposable verification artifacts.
- Follow the parent instructions. Leave data collection, raw files, identifiers, metadata, credentials, access permissions and research work alone. Never import or serve private records. Check the production file list after changes.
- Maintain four pages. Open on Calculator and offer DMR Calculator, Methodology and About. Keep Methodology and About accurate and concise. Race Time Calculator is a working title centralized in index.html. Do not invent author details, endorsements, results or a permanent brand.
- Keep this a portable, browser-local React and TypeScript site with Vite, custom CSS, local fonts and minimal locked dependencies. Retain relative asset paths and static-compatible navigation. No deployment, hosting configuration, additional tools, remote services, tracking or accounts without approval.

## Experience

- Preserve the Athletics Editorial direction. Use sentence case, IBM Plex Sans, tabular figures, precise rules and restrained track detail. Reserve condensed type for primary numerical readouts and tight time fields. Avoid promotional heroes, generic dashboards, gratuitous icons, cards, pills, shadows, gradients and animation.
- Centralize visual tokens in the stylesheet. Maintain warm paper, near-black and track red with deliberate contrast in each mode. Follow system appearance initially, apply saved choices before first paint and keep a labeled sun/moon switch usable without storage. Give both result panels their own light and dark treatments.
- Design for phones first. Stack inputs above results on small screens. Use side-by-side space on wide screens. Retain clear data labels as table columns adapt. Check touch targets, keyboard clearance, zoom, wrapping and landscape. Never hide essential results behind horizontal scrolling.
- Preserve searchable, keyboard-operable distance inputs with custom entry and viewport-aware menus. Keep a single editable time field per race with a numeric keyboard hint and automatic right-aligned hundredths. Preserve formatted pastes and reject invalid clock fields. Preserve editing, selection, pasting, backspace and clearing. Avoid surprising reformatting.
- Require semantic structure, named controls, readable contrast, visible focus, logical keyboard order and non-colour status indicators. Respect reduced motion. Delay error feedback and screen reader updates while typing. Never show fabricated defaults or stale predictions. Keep example loading explicit.

## Shared calculator rules

- Both tools use the same race rows, stopwatch and searchable distance editor. Share 13 default distances across menus and equivalents, keep all 18 standards searchable, and support custom metric, mile and yard input.
- Start with two required performances per runner. Allow unlimited additional removable rows independently for the main athlete and each of four relay runners. Preserve entries across navigation and never substitute an optional row for a required one.
- Pass all valid entries in order to the shared array-based PredictionModel. Respect minimumPerformances and supportsAdditional. Only the first two count for the current provisional calculation. Indicate this when extra rows exist. No averaging or new fitting without approval.
- DMR uses four optional names and the fixed 1200, 400, 800, 1600 m order. Evaluate all 16 predictions and all 24 unique assignments outside React. Reject incomplete or unsupported results. Minimize full-precision time with deterministic ties and round only for display. Explain omitted race factors below the tool.
- Test stopwatch editing, invalid pastes, dynamic rows, model replacement and relay assignments including ties and numerical precision. Exercise both calculators and both articles in both themes.

## Calculations and verification

- Keep normalized metres and seconds, conversions, clock formatting and pace math in pure utilities. Preserve exact mile distances. Maintain a typed independent model with support checks, validation, predictions, warnings and optional uncertainty. Keep equations out of React. Accept either order and update results without submission.
- Keep provisional status and limitations in Methodology and technical documentation. Review disclosures before publication. Never apply the dataset ratio to website inputs by default. Require research approval for model changes, ranges, additional inputs, uncertainty and scientific claims. Keep classifications internal and explain them on Methodology. Show only Distance and Time in the selectable equivalent table.
- Reject invalid, non-finite, unstable or out-of-bounds calculations gracefully. Test small and large values, precision, rounding carries, reference calculations, reversed races, exact anchors and replacement-model behavior.
- Run npm test and npm run build. Exercise inputs, navigation, theme persistence, table selection, validation and assets in a browser. Inspect both themes at 320, 375, 390, 430, 768, 1024 and 1440 CSS pixels plus short landscape. Distinguish simulations from real-device, keyboard and assistive technology testing. Get permission before installing browsers.
- Keep README current for setup, model integration and limitations. Avoid duplicate documentation.
