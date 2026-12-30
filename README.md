# Karnataka Crop Advisor

A Flask field planner for Karnataka. Crop fit, price provenance and uncertain returns are shown separately. The application uses Python, Jinja, SQLite, CSS and plain JavaScript.

## Comparison, graphs and evaluated training

After signing in, choose **Comparison & Graphs** in the navigation (`/comparison`). **Train & refresh graphs** audits the original selected `crop.csv`, creates a separate cleaned copy, runs chronological evaluation and refreshes the graphs. Check **Fetch fresh API test data** to fetch daily prices and Belagavi/Udupi/Kodagu weather into the run's isolated `api_snapshot` directory. Historical price evaluation reads a snapshot of the existing monthly archive. Comparison jobs never update the production API cache, source CSV, saved reports, price/yield/cost references or model files. Only one comparison job runs at a time per server process; failed runs retain the previous completed results.

Local SVG charts show record disposition, held-out classifier metrics, validation across years, per-crop F1, a model-selectable confusion matrix, historical price errors, actual versus predicted monthly prices and current API quotes versus original-model seasonal scenarios. CSV/JSON downloads include exact metrics, the cleaned evaluation dataset and correction/review logs. Graphs support SVG export and the page supports Print / PDF. No chart CDN is required.

`comparison.py` evaluates Logistic Regression, the original Random Forest architecture and Extra Trees using the same source features and split rows. The Random Forest clones the original model's parameters (200 trees, unrestricted depth, minimum leaf size 1) and retains its category encoders; it is fitted afresh on earlier years for evaluation. Other classifiers use one-hot categories. Numeric imputation is fitted inside training folds. Three expanding-year validation folds select a model; the latest supplied year is held out from fitting. The original saved model's historical training split is not verified, so its predictions on potentially seen source rows are not advertised as independent accuracy. Crop labels still require field verification.

`dataset_audit.py` normalizes exact known names/aliases, quarantines unknown labels, impossible measurements and exact-input label conflicts, and retains the earliest duplicate feature/label record. It never relabels a crop to agree with a model. Unused missing MSP values are retained as unknown, not fabricated. The original 8,000 rows currently have no missing crop-training values, duplicates or conflicting labels; 2,560 MSP cells are missing but are not crop-classifier inputs. All 8,000 rows are retained. The latest original-architecture refit achieved 90.22% held-out accuracy and 89.64% macro F1; this reflects the evaluated model configuration, not newly verified field labels.

`live_evaluation.py` tests the original saved models on an isolated current API snapshot. Quote screening is reused, and the original price model's outputs for all three season inputs are displayed beside observed quotes. These are descriptive gaps, not matched future-price forecast errors. Current-weather probes replace only temperature/humidity; soil and seasonal rainfall stay at reference values. These are stress/compatibility probes, not crop-accuracy tests: the APIs supply no verified crop-success labels. Failed refreshes and stale observations remain explicitly identified.

Price evaluation reuses `training.train_market`: complete monthly history, lag features, chronological validation and final test months, Random Forest versus last-month persistence. It reports MAE/RMSE in INR/quintal, MAPE and R² rather than misleading regression “accuracy”. Partial history and missing metrics are disclosed. These benchmark artifacts are saved under `HariPrasad/models/trained/comparisons/`; they do not overwrite the active recommendation release.

To reproduce from PowerShell:

```powershell
.\.venv314\Scripts\python.exe HariPrasad\comparison.py --refresh-live
```

The initial December 26, 2026 run evaluated 8,000 labelled rows, with 1,114 rows held out in 2026. Test accuracies: Random Forest 89.68%, Logistic Regression 87.25%, Extra Trees 86.80%. Downloaded price history provided 229 usable examples for 2 crops in 17 districts; the selected last-month baseline's test MAE was ₹285.49/quintal across 68 test examples. These are run-specific results, not promises for future data. The history request retrieved 34/161 reports and encountered provider rate limits.

## Run locally on Windows

The prepared workspace uses Python 3.14.6:

```powershell
cd D:\Research_Crop-main
.\.venv314\Scripts\python.exe HariPrasad\app.py
```

For a fresh environment:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r HariPrasad\requirements.txt
.\.venv\Scripts\python.exe HariPrasad\app.py
```

Open http://127.0.0.1:5000 and create an account. There are no default credentials. Retain the pinned scikit-learn 1.9.0 version and download real Git LFS artifacts rather than pointer files. Model paths are relative to the application, not the shell working directory.

## Recommendation rules

1. Use the **original bundled crop classifier**. It is explicitly pinned so comparison training cannot silently switch crop recommendations. District evidence is a separate, disclosed ranking layer; model probabilities and model artifacts are unchanged.
2. Require an **unrounded raw model score of at least 5%**. This is a configurable engineering screening rule (`MIN_RAW_FIT`), not a calibrated success probability or a field-validated agronomic threshold.
3. Display **relative fit**: the class score divided by all class scores in the requested duration, before thresholding. The denominator includes low-score classes. A sole displayed perennial need not have 100% relative fit. Select up to five qualifying candidates per duration.
4. Obtain a screened recent market quote, then an eligible monthly forecast, then a screened bundled price-model estimate. The bundled model receives the current Indian-calendar year. The dataset's last reference year is metadata in `feature_config.json`; inference beyond it is disclosed, not presented as a newly trained model.
5. Price screening and field fit are separate. The shortlist remains visible when a quote is missing. Signed negative net returns remain in calculations and saved data, but the interface describes them as **Cost recovery gap ₹amount**, never as positive earnings or a fabricated zero. Zero is labelled break-even. This applies to every district, including Udupi Rice.
6. **Rank estimated net profit high to low within each harvest duration.** Annual crops and mature perennial harvests remain separate. Price sources can differ within a duration; source, date and confidence remain visible on every card. The separate field-fit shortlist prioritizes source-listed district crops that pass the cutoff. Alternative selectors offer district evidence/field fit, ascending return, relative fit and fit-weighted return.

`district_crop_evidence.json` records reviewed government/NABARD sources for all 31 districts. `/districts` exposes the mapped crops and source links. References are dated; unsupported crop names are not invented. Udupi's source-listed Rice remains in the field-fit shortlist when it passes screening; its financial position follows calculated profit. Historical source lists may omit newer or minor crops, so absence is not a crop ban.

The results show fixed **profit or cost recovery gap per hectare** beside totals for **0.1–1,000 hectares**. Revenue, cultivation, transport and sensitivity totals scale with area. Monetary components are rounded to paise before calculating signed net return. These are scenarios, not exact farm earnings. Each card includes a separate editable farm-price/yield/cost/transport calculator; edits are labelled unsaved assumptions and do not change the original saved snapshot.

Positive profit below 10% of total cost is marked **Near break-even**. This is a transparent interface screening rule, not an agronomic standard. Such values are retained rather than inflated; the break-even price and downside scenario help expose their fragility. An explicit “Plan crops for [district]” link on the live-data page transfers that district's profile to the planner, avoiding a previously selected district being reused accidentally.

Perennial figures describe a mature plantation's reference harvest. They are not annualized and exclude establishment time. A new planting needs a multi-year cash-flow model before investment comparisons are meaningful.

## Price units, varieties and review guards

`price_policy.py` contains reviewable per-crop INR/quintal bounds. These are deliberately broad engineering guards, **not official current market ranges or MSPs**. Passing a bound does not verify a price. Relevant strict examples: Arecanut 10,000-100,000; mass-priced dehusked Coconut 1,000-12,000 INR/quintal. Change the policy only with product- and unit-specific evidence.

- Explicit mass units are converted (kg ×100, tonne ÷10, quintal unchanged). Count/bag/unknown units are not converted by guessing a weight.
- Arecanut, Coconut and Coffee require a record-level mass unit and a recognized product form. A dataset-wide “quintal” note does not resolve known product ambiguity. Husk/fresh/unknown arecanut and unspecified/count-based coconut are excluded from calculations.
- Regular crop quotes can retain a declared dataset unit or legacy-cache assumption, with a low-confidence warning. Legacy caches are re-screened at read time; old `unit=INR/quintal` fields cannot bypass strict product rules.
- Quotes are aggregated only within one commodity/variety/grade group. On the latest eligible date, choose the most represented group, with a deterministic lexical tie-break. Other varieties are not averaged into it.
- Prefer eligible district quotes, otherwise disclose a Karnataka fallback. A rejected row is still visible on the data page with reasons. Recent means at most seven days old.
- Monthly aggregate data cannot establish the required nut/coffee product equivalence and is excluded from those products' training/inference. All price sources are checked against the bounds.
- Farm-gate Rice calculations require an explicitly named paddy commodity for daily quotes. Milled-rice quotes are not substituted for paddy. The existing monthly Rice series has an unverified farm-harvest basis and is skipped for this crop's farm inference. The original bundled fallback remains explicitly unvalidated; verify sale form and yield. Descriptive comparison diagnostics retain their original price-series meaning.
- Fallback estimates show **Low confidence**, an assumed ±20% price range, source and quality notes. A model value below the static support-price reference is flagged; it is not clamped to an alleged MSP.

MSP is not an automatic market-price floor and the dataset's generic “Rice” label does not establish equivalence to paddy. The [official MSP table](https://dfpd.gov.in/msp-for-wheat-and-rice/en) distinguishes paddy categories. The [Kerala statistics department's market tables](https://www.ecostat.kerala.gov.in/data-subset/563) also distinguish coconut by count/mass and arecanut product form; those distinctions motivate conservative screening, not a Karnataka price assertion.

## Economics and sensitivity

```text
transport = reference transport per quintal × yield
total cost = reference cultivation cost + transport
revenue = selected price × reference yield
net return = revenue - total cost
BCR = revenue / total cost
margin = net return / revenue × 100
low scenario = (0.8 × price) × (0.8 × yield) - cultivation - transport_per_q × (0.8 × yield)
high scenario = (1.2 × price) × (1.2 × yield) - cultivation - transport_per_q × (1.2 × yield)
```

`district_economics.py` selects at least five valid supplied `crop.csv` records for district + crop + season; otherwise it pools seasons within district + crop. If fewer than five district records exist, it explicitly falls back to `crop_reference.csv`. Medians of local yield, cultivation cost and transport replace statewide economic assumptions, while original second-stage model inputs remain unchanged. Non-finite/negative values, inconsistent cost components and future-year rows are excluded. Source years, count, component medians and cost quartiles are displayed. Component medians are reconciled to the total with a labelled adjustment where necessary.

**These are historical dataset estimates, not independently verified farm-cost measurements.** Online SLBC scale-of-finance tables are lending benchmarks, including regional ranges; they are not treated as exact district expenses. No cost was reduced or price increased to force a positive return. To calculate using actual expenses, enter the farm's own price, yield, cultivation expenses and transport in the separate calculator.

The ±20% scenarios are **sensitivity assumptions, not confidence intervals**. Cultivation cost stays fixed; transport varies with harvested quantity. Area controls scale base values and range endpoints. Transport is an additional cost; exclude it from any entered cultivation total. Local costs are not automatically inflation-adjusted, and perennial budgets still exclude establishment years.

The selected season affects model inputs but does not turn a current quote into a harvest-price forecast. Presets already set district, season and duration together; regression tests verify that behavior. Zone/soil selections inconsistent with the district preset raise warnings without overwriting actual field inputs.

## Live data and training

Sign in and open **Live data** to fetch modelled Open-Meteo weather and reported mandi prices. The keyed daily source uses `DATA_GOV_IN_API_KEY`; without it the configured public proxy is used. Caches and archived public observations live under `HariPrasad/data/live/`.

The local server must run with outbound HTTPS access. Windows socket error 10013 means the server process is restricted; it is not evidence that the provider or user's internet is down. Launch from a normal local terminal or an explicitly approved network-enabled process. Do not disable certificate verification or firewall protections. Invalid JSON, HTTP failures and denied network permissions are reported separately; failed refreshes preserve prior cached records and never mark estimates as fresh quotes. The results page offers connection details and a Live data retry link. After resolving a connection issue, generate a new report; saved reports retain their original refresh status.

Current weather is **not automatically written into climate-average inputs**. In particular, current/weekly rain cannot stand in for the training dataset's rainfall total. Weather prefill needs a defined, matching aggregation period and suitable history; that enhancement remains deferred.

```powershell
.\.venv314\Scripts\python.exe HariPrasad\pipeline.py --fetch --train
```

Training is explicit. Monthly models require completed history, chronological train/validation/test splits, and comparison against last-month persistence. All crop classes/features must match the application's encoder schema. The CLI publishes a release only after both stages finish. New releases use compressed model files, with legacy uncompressed releases supported. Monthly price inference can use this release; crop recommendations remain pinned to the original bundled classifier. Comparison-page training publishes separate evaluation artifacts only.

Weather and market prices do not provide crop-success labels. Crop training still uses the supplied labelled CSV; its provenance is not independently established. Monthly price training requires adequate history and will fail clearly when it is unavailable.

## Smaller model artifacts

The bundled model loader prefers `.pkl.gz` files and supports original `.pkl` files. Compression preserves every model parameter and prediction; it does not prune or retrain trees.

```powershell
.\.venv314\Scripts\python.exe HariPrasad\compress_models.py
```

In this workspace compression reduced the classifier from 103,425,707 to 10,116,528 bytes and regressor from 116,294,711 to 27,968,354 bytes. Originals are retained as backups; deploy the compressed pair plus encoders/config/reference files. Keeping both pairs in the workspace does not reduce total local storage. Only load trusted model files.

## Saved reports and account recovery

Each completed calculation is automatically saved to the signed-in user's SQLite account. **Saved reports** reopens immutable values without refreshing market data or rerunning models. Accounts cannot access another user's report by guessing its URL. The report records timestamp, inputs, exclusions, model source and price provenance.

Accounts and reports are in `HariPrasad/instance/accounts.sqlite3`; the generated session key is beside it. Back up this private directory. Tests use isolated copies and do not create test users or reports in the normal database.

The local recovery flow uses administrator-issued links. After independently verifying account ownership, an administrator can run:

```powershell
.\.venv314\Scripts\python.exe -m flask --app HariPrasad/app.py issue-reset person@example.com
```

Share the resulting link privately with the verified owner. The random token is stored only as a hash, expires in 15 minutes, and is single-use. A successful reset invalidates existing sessions and all other reset links. The token is carried in the URL fragment to keep it out of ordinary request logs. Use `PUBLIC_BASE_URL` for hosted links. The **Forgot your password?** page explains the administrator process. Automated email delivery and email verification are not configured.

## Tests

```powershell
.\.venv314\Scripts\python.exe -m pip install -r HariPrasad\requirements-dev.txt
cd HariPrasad
..\.venv314\Scripts\python.exe -m unittest test_app test_live_data test_correctness test_district_economics test_district_visibility test_comparison test_dataset_audit -v
..\.venv314\Scripts\python.exe test_browser.py
```

The suite covers real district/season inference, threshold and group-ranking rules, unsupported units/product forms, quote groups, transport/sensitivity, year rollover, release activation/fallback, report ownership, authentication and reset-token lifecycle. The browser journey checks presets, grouping, alternative ranking views, area/range scaling, saved reports and mobile overflow. Provider calls are mocked in tests; passing tests do not certify external feed uptime or agronomic validity.

## Production WSGI and HTTPS setup

`HariPrasad/serve.py` runs Waitress on **127.0.0.1:8000**, trusts forwarding headers only from one local proxy and validates the public host. `Caddyfile.example` provides an HTTPS reverse proxy configuration. The launcher requires a strong `SECRET_KEY`, `COOKIE_SECURE=1` and an HTTPS `PUBLIC_BASE_URL`. The Flask development server remains for local use.

Install the production dependency, configure your real DNS name and secrets, and then run:

```powershell
.\.venv314\Scripts\python.exe -m pip install -r HariPrasad\requirements-production.txt
# Set SECRET_KEY securely, COOKIE_SECURE=1, CROP_DOMAIN and PUBLIC_BASE_URL first.
.\.venv314\Scripts\python.exe HariPrasad\serve.py
# In a separate service/process on the same host:
caddy run --config Caddyfile.example --adapter caddyfile
```

Keep port 8000 private. Configure DNS, inbound HTTPS/ACME access, service supervision and backups on the target host. See [Waitress proxy arguments](https://docs.pylonsproject.org/projects/waitress/en/stable/arguments.html) and [Caddy automatic HTTPS requirements](https://caddyserver.com/docs/automatic-https). The setup files do not themselves deploy a public site or provision DNS. No public deployment or certificate issuance was performed in this workspace.

The original PDF in `output/pdf/` documents the earlier implementation. Use the current source and this README for the corrected behavior.


### District prices and profit ordering (30 December 2026)

Recommendations default to net profit **high to low within each harvest duration**, across price sources. Each card retains source, date, confidence and product information; the district/field-fit shortlist is separate. Signed losses remain expense gaps. Crop classification, district budget assumptions and the profit formula are unchanged.

`Paddy(Common)` is recognized as paddy. Daily refreshes preserve district/product/variety/grade history instead of replacing yesterday's observations. Same-day records are quotes; older district records (at most 30 days) support explicitly labelled short-term estimates. Without a local reference, a screened recent statewide quote or a labelled unvalidated model fallback is used. No model guarantees today's exact price for an unreported crop.

The price test uses earlier reporting dates to predict later reports. Last-report persistence, three-report median and a Random Forest price-ratio model are compared on validation MAPE; the chosen method is measured on a later test period before refitting. The initial run selected persistence, with 9.11% test MAPE and INR 299.36/quintal MAE across 260 reports (18 crops, 24 districts). These are short-window results, not harvest forecasting accuracy. Supplemental reviewed public quotes are excluded from training/tests. Udupi's INR 2,600 paddy reference is dated 22 December, corroborated on ACROP and TradeWiser; it is not a newly observed quote.

Local maintenance commands, from the repository root:

```powershell
.venv314\Scripts\python.exe HariPrasad\market_history_fetch.py
.venv314\Scripts\python.exe HariPrasad\market_prices.py
.venv314\Scripts\python.exe HariPrasad\price_audit.py
```

The first command retrieves public API history (network access required); subsequent commands rebuild/test prices and audit all 279 district/season/duration combinations. Artifacts remain local in `HariPrasad/models/district_prices/`. See **Comparison & Graphs → District price comparison** for metrics, source coverage and downloadable checks. The older classifier comparison training button remains isolated and does not switch production models. Reviewed supplemental quotes live in `data/live/reviewed_prices.json`, retain their source/date, and expire under the same 30-day rule.


## Clone this published snapshot

```powershell
git lfs install
git clone https://github.com/Hariprasad032004/Crop_Recomend.git
cd Crop_Recomend
git lfs pull
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r HariPrasad\requirements.txt
.\.venv\Scripts\python.exe HariPrasad\app.py
```

This snapshot includes the production models, selected public market caches and latest comparison reports so the existing graphs are available after cloning. Reports and references retain their original observation/evaluation dates; cloning does not refresh them. Runtime accounts, saved user reports, session keys, environments and temporary files are excluded. Create a new account locally. For updated market history and price tests, run the maintenance commands above using your virtual environment's Python executable.
