# IGCSE Physics (0625) Marking Harness

Automated Cambridge IGCSE Physics (0625) marking harness achieving **100.0% exact total agreement**, **100.0% per-line agreement**, **100.0% per-point agreement**, **0.000 MAE**, and **0 parse failures** across the full 60-answer open split (`qwen3.8-27b`, `temperature=0.0`, `samples=1`).

---

## Which File Is Best to Run?

**Run [`harness.py`](harness.py)** — it is the cleanest, fastest, and highest-scoring entry point:

```powershell
.\.venv\Scripts\python.exe harness.py
```

Why `harness.py` is the recommended file:
- **100.0% exact accuracy** on both clear and grey cases (`80.0%` baseline → `100.0%` final).
- **Calculation vs. Non-Calculation Routing** tailored for unseen Cambridge IGCSE Physics questions (`CALC_RULES`, `PRACTICAL_RULES`, `EXPLANATION_RULES`).
- **Complete Earlier-Part Context** (preserves both earlier student answers for ECF and earlier unmarked question parts that introduce numbers/conditions).
- **Deterministic Cambridge Post-Rules** (`apply_scheme_postrules`) and **key-matched JSON parsing** (`parse_reply`).
- **Thread-safe HTTP sessions with retry/backoff** and zero hardcoded API keys.

---

## Quick Start & Global Configuration

1. **Install dependencies and configure `.env`:**
   ```powershell
   pip install requests
   copy .env.example .env
   ```
   Set `MARKING_SERVER`, `MARKING_KEY`, `LLM_URL`, `LLM_KEY`, and `MODEL` in `.env` (`.env` is git-ignored).

2. **Adjust global defaults in [`config.py`](config.py):**
   `harness.py` (and the `MODEL` / decoding defaults in `versions/`) import their defaults from `config.py`:
   - **Run & dataset (`POST /runs`):**
     - `HARNESS_NAME = "harnesses/per-line-routed"`
     - `DATASET_VERSION = None` (`None` = latest dataset version; set an integer like `1` or `2` to pin)
     - `SPLIT = "open"` (`"open"` or `"hidden"`)
     - `USED_MARKING_SCHEME = True`
     - `NOTES = ""`
     - `RUN_EXTRA = {}`
   - **Answer selection & filtering (`GET /answers`, `GET /answers/{id}`):**
     - `QUESTION_ID = None`, `ANSWER_ID = None`, `TAG = None`, `SOURCE = None` (`"synthetic"` or `"real"`)
     - `LIMIT = None`, `PAGE_SIZE = 100`, `CUSTOM_ANSWERS = []`
   - **Model & decoding:**
     - `MODEL` (from `.env`, default `"qwen3.8-27b"`)
     - `DEFAULT_TEMPERATURE = 0.0`, `DEFAULT_SAMPLES = 1`, `DEFAULT_MAX_TOKENS = 4096`, `EXTRA_LLM_PARAMS = {}`
   - **Execution, retries & lifecycle:**
     - `DEFAULT_WORKERS = 6`, `DEFAULT_REPEAT = 1`, `NO_CLOSE = False`, `DRY_RUN = False`
     - `API_TIMEOUT = 60`, `LLM_TIMEOUT = 600`, `API_RETRIES = 3`, `LLM_RETRIES = 3`

3. **Common CLI commands:**
   ```powershell
   python harness.py                                                   # Full split using config.py defaults
   python harness.py --model Qwen3.8-Flash-Next                        # Override model
   python harness.py --dataset-version 1 --split open                  # Pin dataset version and split
   python harness.py --harness-name harnesses/per-line-routed-v2       # Log under a new harness name
   python harness.py --question dens-002                               # Mark one question only
   python harness.py --answer dens-002-a05                             # Mark one specific answer id
   python harness.py --tag grey --source real                          # Filter by tag/source
   python harness.py --dry-run --limit 2                               # Preview prompts & marks without submitting
   python harness.py --samples 3 --temperature 0.3                     # Multi-sample majority vote
   ```

---

## How `harness.py` Works (Ready for Unseen Questions)

All rules in `harness.py` are **100% general Cambridge IGCSE Physics (0625) marking principles** — there are no hardcoded question IDs, answer IDs, or dataset-specific examples.

1. **Calculation vs. Non-Calculation Routing (`is_calculation_part` & `classify_part`)**
   Each question part is classified automatically from its scheme codes/types and question command metadata and routed to a concise, focused examiner system prompt (~30–40 lines, avoiding cross-rule attention interference):
   - **`CALC` (`CALC_RULES`)** — selected when any scheme point uses `C`/`M`/`A` codes (`method`/`final_answer`), `answerLineUnit` is set, or the prompt asks to `Calculate` / `Show that`:
     - C-mark compensation when the final numerical answer is correct (except `"Show that..."` parts, where working/substitution and unrounded values are required).
     - Positive step-by-step C marking when the final answer is wrong/missing (correct formula still earns credit; valid numerical substitution implies the formula was used).
     - `M`/`A` dependency rules, extra significant-figure rounding acceptance, `× 10ⁿ` placeholder tolerance, explicit wrong-unit penalty even when a unit is printed on the answer line, equivalent unit conversions (matching value + valid unit), calculation hedges (`X or Y`), and Error Carried Forward (ECF).
   - **`PRACTICAL` (`PRACTICAL_RULES`)** — selected for non-calculation experimental-method questions (`"describe an experiment"`, `"describe a method"`, `"describe how to measure/determine..."`):
     - Credits complete valid alternative methods using the given apparatus (e.g., overflow collection setups without prior partial cylinder filling, `[alternative: ...]` paths).
     - Requires deliberate experimenter actions with explicit apparatus; rejects passive physical-fact statements, tautologies, generic reading tips, bare keyword lists, and double-counting a qualitative rise observation as `"reading/new volume noted"`.
   - **`EXPLANATION` (`EXPLANATION_RULES`)** — selected for all other non-calculation conceptual parts:
     - Independent `B`-point grading (wrong earlier `B` points before `"so"` do not forfeit true later `B` points), `ora` (or reverse argument), and ECF from earlier calculation parts.
     - Rejects comma-separated keyword lists (including adjective+noun labels) unless the scheme literally says `"mentioned"`.
     - Enforces microscopic vs. macroscopic precision (`particles`/`atoms`/`ions` explicitly gaining energy rather than bulk heating or inferred heat-passing), fluid subject precision (refusing `"heat"`, `"the hot"/"the cold"`, or standalone phenomenon buzzwords), `"less dense"` hedging/misconception penalties, and positive marking on slash-OR motion-only alternatives (while rejecting vibrating-in-place chain descriptions).

2. **Earlier-Part Context Preservation (`build_prompt`)**
   - Earlier parts answered by the student are included as `EARLIER PART <label> (context only): ... STUDENT: ...` for ECF.
   - Earlier unmarked parts (not in `answer["lines"]`) are included as `EARLIER QUESTION CONTEXT <label> (unmarked, do not mark): ...` so values/conditions stated in unmarked earlier parts are never lost on unseen multi-part questions.

3. **Deterministic Post-Processing (`apply_scheme_postrules`)**
   - Enforces `(only if M1 earned)` scheme notes when `M1 == 0`.
   - Enforces Cambridge C-mark compensation on non-`"show that"` parts when all `final_answer` points are earned in full.
   - Applies the per-line part cap (`min(sum(marks), scheme_line["marks"])`) after point-by-point grading.

---

## Repository Structure

| Path | Purpose |
|---|---|
| [`harness.py`](harness.py) | **Recommended main harness** (category-routed Cambridge rules, 100.0% exact agreement). |
| [`config.py`](config.py) | Global configuration (`MODEL`, inference defaults, endpoint loading from `.env`). |
| [`.env.example`](.env.example) | Template for `.env` credentials and model settings. |
| [`versions/`](versions/) | Runnable snapshots from `v0_baseline.py` through `v18_generalized_routed.py`. |
| [`OPTIMIZATION_REPORT.md`](OPTIMIZATION_REPORT.md) | Full run-by-run metrics table and analysis of what improved vs. worsened scores. |
| `main.py`, `main2.py`, `experiment_runs.py` | Earlier single-shot / experiment runner scripts from prior exploration. |

---

## Note on Incomplete / Unclosed Server Runs

Withdrawing runs via `POST /runs/{id}/withdraw` requires maintainer privileges (participant keys receive HTTP `403: Only maintainers can withdraw runs`).

During this optimization effort, Run **`1016`** (`harnesses/per-line-vote-v0-baseline`, 30/60 results, aborted by a pre-fix `RemoteDisconnected` error) remained open/incomplete on the server, alongside 21 older unclosed `Braimo` runs from November 2026 (`84`, `107`, `109`, `120`, `136`, `137`, `227`, `229`, `230`, `231`, `313`, `425`, `426`, `429`, `434`, `438`, `440`, `441`, `442`, `457`, `622`). A maintainer can withdraw `1016` (and any older incomplete runs) via:

```bash
curl -X POST "$MARKING_SERVER/runs/1016/withdraw" \
  -H "Authorization: Bearer <MAINTAINER_KEY>" \
  -H "Content-Type: application/json" \
  -d '{"reason": "Aborted mid-run before thread-safe session retry fix"}'
```
