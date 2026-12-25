# Race Time Calculator

A local React and TypeScript site with four static hash routes. Open the main calculator at #/, the Distance Medley Relay at #/dmr, Methodology at #/methodology or About at #/about. Inputs live in memory across navigation. Reset, loading an example or reloading replaces the relevant entries. Only a manual appearance preference is stored on the device.

## Local use

Use Node.js 24 or newer with npm. This Mac has a local Apple Silicon Node 24.14.0 distribution with npm 11.9.0 inside the ignored .node folder. No global installation is required here.

```sh
cd ~/Desktop/RunningProject/website
export PATH="$PWD/.node/bin:$PATH"
export npm_config_cache="$PWD/.npm-cache"
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Open http://127.0.0.1:5173/ and press Control-C in Terminal to stop. Dependencies are already installed here. On a fresh machine use a compatible local Node and npm, enter the website directory and run `npm ci` once with the supplied lockfile before starting. The local runtime and dependency directories are disposable and machine-specific.

```sh
npm test
npm run typecheck
npm run build
npm run preview -- --host 127.0.0.1 --port 4173 --strictPort
```

Build includes type checking. Preview serves dist at http://127.0.0.1:4173/ until Control-C. Only dist is intended for a future static host. Resolve the asset URLs over HTTP. The root Pages workflow publishes only the tested build on approved main pushes. The build includes JS dependency notices and both SIL Open Font License texts.

## Interface and inputs

- index.html sets the working name and restores appearance before first paint. src/main.tsx handles the pages and accessible sun/moon switch. The default follows the system until the user chooses an appearance.
- src/style.css uses a warm cream page, lighter input surfaces and a complementary result panel, charcoal, track red, thin rules, sentence-case IBM Plex Sans and tabular figures. Barlow Condensed is reserved for large time results and tight clock fields. Both panels follow the active theme.
- src/Calculator.tsx contains the two pages, common row editor and result components. src/races.ts owns row operations and conversion into an ordered array of performances. Each athlete starts with two required races and can independently add or remove any number of extra races. The two required rows stay in place. Editable relay names fall back to Runner 1 through Runner 4.
- src/Inputs.tsx contains the combobox and numeric text field. src/units.ts owns exact conversions, clocks and paces. Plain distances mean metres. Custom entries accept m, km, k, mi, miles and yd. Use decimal points and optional thousands commas. One mile equals 1609.344 m.
- Menus and the equivalent times table share the same 13 defaults in src/units.ts. Both display 100, 200, 400, 800, 1000, 1500 and 1600 m, 1 mile, 3000 and 3200 m, 2 miles, 5000 and 10000 m. Search also includes 60, 300, 500, 600 and 2000 m. The table adds nonstandard targets and input distances used by the model. Select a table distance to change the target.
- src/stopwatch.ts aligns digits from the right in hundredths. Typing or pasting 95 gives 0.95 and 42780 gives 4:27.80. Backspace shifts digits back. Pasting a conventional time replaces the field, so 14:35 becomes 14:35.00. Decimal seconds accept a point or comma. Formatted pastes support up to two decimal places. Invalid clock groups stay editable and prevent use of that race. Enter 10000 for one minute. A formatted paste of 60.00 also converts to one minute.

## Shared prediction model

Methodology describes the provisional status and limitations of both calculators. Review scientific disclosures before public release.

src/model.ts defines PredictionModel and selects activeModel for both calculators. Pass normalized performances in entry order and target metres. Every complete supported performance reaches predict. Missing required rows block calculation. The provisional implementation declares minimumPerformances = 2 and supportsAdditional = false. It uses only the first two races, sorted internally. Extra entries remain in state and do not influence the estimates, classifications, table distances or relay assignment.

For times in seconds and distances in metres, k = ln(T₂/T₁) / ln(D₂/D₁) and T(D) = T₁ × (D/D₁)^k. The two anchors are exact. The longer race must take longer. The prototype permits 1 m to 1000 km and 0.01 s to 24 hours. Unusual speed, close distances, faster long-race pace and distant extrapolation may trigger cautions. These are engineering checks. The dataset's 1.5 ratio does not apply. Predictions have no validated accuracy or uncertainty estimates.

To replace the model, implement supports and predict, set minimumPerformances and supportsAdditional, and change activeModel. Return a time and warnings or a readable error. The optional interval field is reserved for future validated estimates. Update model-specific copy, display bounds and reference tests alongside any research change.

## Distance medley relay

src/dmr.ts predicts each runner at 1200, 400, 800 and 1600 m. All 16 cells must be usable. A warning may concern a candidate leg outside the chosen lineup. The optimizer sums all 24 bijections without intermediate rounding. Exact ties keep the first lexicographic runner order. Total and splits are displayed separately to hundredths, so rounded splits may differ slightly from the displayed sum. The 24-hour clock bound also applies to the total. The estimate ignores exchanges, rolling starts, tactics and personal preferences.

## Verification

npm test runs the Node tests in tests/*.test.mjs. For a browser smoke test on a fresh calculator tab at the development URL, run the following in the browser console. It changes entries and toggles the theme.

    await (await import('http://127.0.0.1:5173/tests/browser.mjs')).checkCalculator()

Before release check real iOS and Android keyboards, touch, clipboard, zoom, assistive technology and other browser engines. WebKit viewport simulation cannot establish those behaviors. Final mathematical validation, authorship and branding remain open.
