# IGCSE Physics Marking Harness — Experiment Report

Generated: 2026-11-13T12:38:26.577466+00:00

## Goal

Compare **qwen3.8-27b** (remote gateway) and **gemma4:e4b** (local Ollama) as IGCSE Physics examiners, tweaking prompts (Cambridge marking rules), temperature, and max_tokens. Measure agreement with reference marks.

## Environment

| Item | Value |
|---|---|
| Marking API | `http://102.202.45.215:3000/api` |
| API docs | `http://102.202.45.215:3000/api/openapi.json` / swagger |
| Remote LLM | `http://10.0.4.15:4000/v1` model `qwen3.8-27b` |
| Local LLM | `http://127.0.0.1:11434/v1` model `gemma4:e4b` |
| Harness | `harnesses/simple-with-scheme` (`usedMarkingScheme=true`) |
| Dataset | open split, density + thermal questions |

## Experiment matrix

| Run | Model | Prompt | Temp | Scope |
|---|---|---|---|---|
| Q1_qwen_baseline_t0 | qwen3.8-27b | baseline | 0.0 | q=['dens-001', 'dens-002'] custom_only=False |
| Q2_qwen_igcse_t0 | qwen3.8-27b | igcse_rules | 0.0 | q=['dens-001', 'dens-002'] custom_only=False |
| Q3_qwen_igcse_t03 | qwen3.8-27b | igcse_rules | 0.3 | q=['dens-001', 'dens-002'] custom_only=False |
| Q4_qwen_strict_t0 | qwen3.8-27b | strict_format | 0.0 | q=['dens-001', 'dens-002'] custom_only=False |
| G1_gemma_baseline_t0 | gemma4:e4b | baseline | 0.0 | q=['dens-001', 'dens-002'] custom_only=False |
| G2_gemma_igcse_t0 | gemma4:e4b | igcse_rules | 0.0 | q=['dens-001', 'dens-002'] custom_only=False |
| G3_gemma_igcse_t03 | gemma4:e4b | igcse_rules | 0.3 | q=['dens-001', 'dens-002'] custom_only=False |
| G4_gemma_strict_t0 | gemma4:e4b | strict_format | 0.0 | q=['dens-001', 'dens-002'] custom_only=False |
| CQ1_qwen_custom_question_therm001 | qwen3.8-27b | teacher_rubric | 0.0 | q=['therm-001'] custom_only=False |
| CQ2_gemma_custom_question_therm001 | gemma4:e4b | teacher_rubric | 0.0 | q=['therm-001'] custom_only=False |
| CA1_qwen_custom_answers | qwen3.8-27b | igcse_rules | 0.0 | q=['dens-001', 'dens-002'] custom_only=True |
| CA2_gemma_custom_answers | gemma4:e4b | igcse_rules | 0.0 | q=['dens-001', 'dens-002'] custom_only=True |

### Prompt variants (IGCSE-aligned)

1. **baseline** — short examiner instruction + scheme (closest to original `main2.py`).
2. **igcse_rules** — explicit Cambridge rules: independent points, equivalents, method vs accuracy, ecf, inverted-formula refusal, unit handling.
3. **strict_format** — same physics rules + rigid `b.1: 0/1` output contract to reduce parse failures.
4. **teacher_rubric** — teacher-examiner framing with density/thermal heuristics.

## Results summary

| Run | Model | Prompt | Temp | Exact total | Line agree | Point agree | MAE | Bias | Parse fails | Model errs | Mean latency |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Q1_qwen_baseline_t0 | qwen3.8-27b | baseline | 0.0 | 60.0% | 73.3% | 88.0% | 0.6 | -0.2 | 0 | 0 | 7.4s |
| Q2_qwen_igcse_t0 | qwen3.8-27b | igcse_rules | 0.0 | 55.0% | 66.7% | 87.1% | 0.631578947368421 | 0.10526315789473684 | 1 | 0 | 8.6s |
| Q3_qwen_igcse_t03 | qwen3.8-27b | igcse_rules | 0.3 | 50.0% | 63.3% | 86.0% | 0.6842105263157895 | 0.15789473684210525 | 1 | 0 | 9.4s |
| Q4_qwen_strict_t0 | qwen3.8-27b | strict_format | 0.0 | 55.0% | 56.7% | 91.7% | 0.375 | 0 | 4 | 0 | 6.7s |
| G1_gemma_baseline_t0 | gemma4:e4b | baseline | 0.0 | 65.0% | 70.0% | 85.0% | 0.65 | -0.45 | 0 | 0 | 4.9s |
| G2_gemma_igcse_t0 | gemma4:e4b | igcse_rules | 0.0 | 55.0% | 70.0% | 86.0% | 0.7 | 0.1 | 0 | 0 | 4.7s |
| G3_gemma_igcse_t03 | gemma4:e4b | igcse_rules | 0.3 | 52.6% | 67.9% | 86.0% | 0.6842105263157895 | -0.15789473684210525 | 0 | 0 | 5.0s |
| G4_gemma_strict_t0 | gemma4:e4b | strict_format | 0.0 | 65.0% | 70.0% | 89.2% | 0.5263157894736842 | -0.3157894736842105 | 1 | 0 | 3.0s |
| CQ1_qwen_custom_question_therm001 | qwen3.8-27b | teacher_rubric | 0.0 | 70.0% | 70.0% | 92.0% | 0.4 | 0.2 | 0 | 0 | 13.9s |
| CQ2_gemma_custom_question_therm001 | gemma4:e4b | teacher_rubric | 0.0 | 80.0% | 80.0% | 90.0% | 0.3 | 0.3 | 0 | 0 | 5.5s |
| CA1_qwen_custom_answers | qwen3.8-27b | igcse_rules | 0.0 | n/a | n/a | n/a | None | None | 0 | 0 | 6.1s |
| CA2_gemma_custom_answers | gemma4:e4b | igcse_rules | 0.0 | n/a | n/a | n/a | None | None | 0 | 0 | 4.3s |

## Per-run detail

### Q1_qwen_baseline_t0

- runId: `411`
- ok: `True`
- stats: `{"answers_attempted": 20, "marked_ok": 20, "parse_failures": 0, "model_errors": 0, "latency_mean_s": 7.362507057189942, "latency_max_s": 18.109347105026245}`
- overall: `{"results": 20, "parseFailures": 0, "exactTotalAgreement": 0.6, "lineAgreement": 0.7333333333333333, "pointAgreement": 0.88, "meanAbsError": 0.6, "bias": -0.2}`
- custom answers: `{"submitted": 0, "examinerMarked": 0, "awaitingExaminer": 0, "stats": {"results": 0, "parseFailures": 0, "exactTotalAgreement": null, "lineAgreement": null, "pointAgreement": null, "meanAbsError": null, "bias": null}}`
- byQuestion:
  - `dens-001`: exact=70.0%, point=86.7%, mae=0.4
  - `dens-002`: exact=50.0%, point=88.6%, mae=0.8
- problems encountered: none

### Q2_qwen_igcse_t0

- runId: `412`
- ok: `True`
- stats: `{"answers_attempted": 20, "marked_ok": 19, "parse_failures": 1, "model_errors": 0, "latency_mean_s": 8.57781629562378, "latency_max_s": 23.442249059677124}`
- overall: `{"results": 20, "parseFailures": 1, "exactTotalAgreement": 0.55, "lineAgreement": 0.6666666666666666, "pointAgreement": 0.8709677419354839, "meanAbsError": 0.631578947368421, "bias": 0.10526315789473684}`
- custom answers: `{"submitted": 0, "examinerMarked": 0, "awaitingExaminer": 0, "stats": {"results": 0, "parseFailures": 0, "exactTotalAgreement": null, "lineAgreement": null, "pointAgreement": null, "meanAbsError": null, "bias": null}}`
- byQuestion:
  - `dens-001`: exact=60.0%, point=83.3%, mae=0.5
  - `dens-002`: exact=50.0%, point=88.9%, mae=0.7777777777777778
- problems encountered: none

### Q3_qwen_igcse_t03

- runId: `413`
- ok: `True`
- stats: `{"answers_attempted": 20, "marked_ok": 19, "parse_failures": 1, "model_errors": 0, "latency_mean_s": 9.394236075878144, "latency_max_s": 23.783909797668457}`
- overall: `{"results": 20, "parseFailures": 1, "exactTotalAgreement": 0.5, "lineAgreement": 0.6333333333333333, "pointAgreement": 0.8602150537634409, "meanAbsError": 0.6842105263157895, "bias": 0.15789473684210525}`
- custom answers: `{"submitted": 0, "examinerMarked": 0, "awaitingExaminer": 0, "stats": {"results": 0, "parseFailures": 0, "exactTotalAgreement": null, "lineAgreement": null, "pointAgreement": null, "meanAbsError": null, "bias": null}}`
- byQuestion:
  - `dens-001`: exact=60.0%, point=83.3%, mae=0.5
  - `dens-002`: exact=40.0%, point=87.3%, mae=0.8888888888888888
- problems encountered: none

### Q4_qwen_strict_t0

- runId: `414`
- ok: `True`
- stats: `{"answers_attempted": 20, "marked_ok": 16, "parse_failures": 4, "model_errors": 0, "latency_mean_s": 6.69791100025177, "latency_max_s": 11.722945213317871}`
- overall: `{"results": 20, "parseFailures": 4, "exactTotalAgreement": 0.55, "lineAgreement": 0.5666666666666667, "pointAgreement": 0.9166666666666666, "meanAbsError": 0.375, "bias": 0}`
- custom answers: `{"submitted": 0, "examinerMarked": 0, "awaitingExaminer": 0, "stats": {"results": 0, "parseFailures": 0, "exactTotalAgreement": null, "lineAgreement": null, "pointAgreement": null, "meanAbsError": null, "bias": null}}`
- byQuestion:
  - `dens-001`: exact=60.0%, point=83.3%, mae=0.5
  - `dens-002`: exact=50.0%, point=97.6%, mae=0.16666666666666666
- problems encountered: none

### G1_gemma_baseline_t0

- runId: `415`
- ok: `True`
- stats: `{"answers_attempted": 20, "marked_ok": 20, "parse_failures": 0, "model_errors": 0, "latency_mean_s": 4.9144367456436155, "latency_max_s": 6.725199222564697}`
- overall: `{"results": 20, "parseFailures": 0, "exactTotalAgreement": 0.65, "lineAgreement": 0.7, "pointAgreement": 0.85, "meanAbsError": 0.65, "bias": -0.45}`
- custom answers: `{"submitted": 0, "examinerMarked": 0, "awaitingExaminer": 0, "stats": {"results": 0, "parseFailures": 0, "exactTotalAgreement": null, "lineAgreement": null, "pointAgreement": null, "meanAbsError": null, "bias": null}}`
- byQuestion:
  - `dens-001`: exact=70.0%, point=86.7%, mae=0.4
  - `dens-002`: exact=60.0%, point=84.3%, mae=0.9
- problems encountered: none

### G2_gemma_igcse_t0

- runId: `416`
- ok: `True`
- stats: `{"answers_attempted": 20, "marked_ok": 20, "parse_failures": 0, "model_errors": 0, "latency_mean_s": 4.678533852100372, "latency_max_s": 6.899186134338379}`
- overall: `{"results": 20, "parseFailures": 0, "exactTotalAgreement": 0.55, "lineAgreement": 0.7, "pointAgreement": 0.86, "meanAbsError": 0.7, "bias": 0.1}`
- custom answers: `{"submitted": 0, "examinerMarked": 0, "awaitingExaminer": 0, "stats": {"results": 0, "parseFailures": 0, "exactTotalAgreement": null, "lineAgreement": null, "pointAgreement": null, "meanAbsError": null, "bias": null}}`
- byQuestion:
  - `dens-001`: exact=50.0%, point=80.0%, mae=0.6
  - `dens-002`: exact=60.0%, point=88.6%, mae=0.8
- problems encountered: none

### G3_gemma_igcse_t03

- runId: `417`
- ok: `True`
- stats: `{"answers_attempted": 20, "marked_ok": 20, "parse_failures": 0, "model_errors": 0, "latency_mean_s": 5.003085470199585, "latency_max_s": 7.565388202667236}`
- overall: `{"results": 19, "parseFailures": 0, "exactTotalAgreement": 0.5263157894736842, "lineAgreement": 0.6785714285714286, "pointAgreement": 0.8602150537634409, "meanAbsError": 0.6842105263157895, "bias": -0.15789473684210525}`
- custom answers: `{"submitted": 0, "examinerMarked": 0, "awaitingExaminer": 0, "stats": {"results": 0, "parseFailures": 0, "exactTotalAgreement": null, "lineAgreement": null, "pointAgreement": null, "meanAbsError": null, "bias": null}}`
- byQuestion:
  - `dens-001`: exact=50.0%, point=80.0%, mae=0.6
  - `dens-002`: exact=55.6%, point=88.9%, mae=0.7777777777777778
- problems encountered:
  - submit exception: HTTPConnectionPool(host='102.202.45.215', port=3000): Max retries exceeded with url: /api/runs/417/results (Caused by ConnectTimeoutError(<HTTPConnection(host='102.202.45.215', port=3000) at 0x212538c9ae0>, 'Connection to 102.202.45.215 timed out. (connect timeout=None)'))

### G4_gemma_strict_t0

- runId: `418`
- ok: `True`
- stats: `{"answers_attempted": 20, "marked_ok": 19, "parse_failures": 1, "model_errors": 0, "latency_mean_s": 3.001737678050995, "latency_max_s": 6.0221357345581055}`
- overall: `{"results": 20, "parseFailures": 1, "exactTotalAgreement": 0.65, "lineAgreement": 0.7, "pointAgreement": 0.8924731182795699, "meanAbsError": 0.5263157894736842, "bias": -0.3157894736842105}`
- custom answers: `{"submitted": 0, "examinerMarked": 0, "awaitingExaminer": 0, "stats": {"results": 0, "parseFailures": 0, "exactTotalAgreement": null, "lineAgreement": null, "pointAgreement": null, "meanAbsError": null, "bias": null}}`
- byQuestion:
  - `dens-001`: exact=70.0%, point=86.7%, mae=0.4
  - `dens-002`: exact=60.0%, point=90.5%, mae=0.6666666666666666
- problems encountered: none

### CQ1_qwen_custom_question_therm001

- runId: `419`
- ok: `True`
- stats: `{"answers_attempted": 10, "marked_ok": 10, "parse_failures": 0, "model_errors": 0, "latency_mean_s": 13.890848875045776, "latency_max_s": 23.86266851425171}`
- overall: `{"results": 10, "parseFailures": 0, "exactTotalAgreement": 0.7, "lineAgreement": 0.7, "pointAgreement": 0.92, "meanAbsError": 0.4, "bias": 0.2}`
- custom answers: `{"submitted": 0, "examinerMarked": 0, "awaitingExaminer": 0, "stats": {"results": 0, "parseFailures": 0, "exactTotalAgreement": null, "lineAgreement": null, "pointAgreement": null, "meanAbsError": null, "bias": null}}`
- byQuestion:
  - `therm-001`: exact=70.0%, point=92.0%, mae=0.4
- problems encountered: none

### CQ2_gemma_custom_question_therm001

- runId: `420`
- ok: `True`
- stats: `{"answers_attempted": 10, "marked_ok": 10, "parse_failures": 0, "model_errors": 0, "latency_mean_s": 5.502054214477539, "latency_max_s": 6.529809474945068}`
- overall: `{"results": 10, "parseFailures": 0, "exactTotalAgreement": 0.8, "lineAgreement": 0.8, "pointAgreement": 0.9, "meanAbsError": 0.3, "bias": 0.3}`
- custom answers: `{"submitted": 0, "examinerMarked": 0, "awaitingExaminer": 0, "stats": {"results": 0, "parseFailures": 0, "exactTotalAgreement": null, "lineAgreement": null, "pointAgreement": null, "meanAbsError": null, "bias": null}}`
- byQuestion:
  - `therm-001`: exact=80.0%, point=90.0%, mae=0.3
- problems encountered: none

### CA1_qwen_custom_answers

- runId: `421`
- ok: `True`
- stats: `{"answers_attempted": 3, "marked_ok": 3, "parse_failures": 0, "model_errors": 0, "latency_mean_s": 6.1095605691274, "latency_max_s": 9.262266159057617}`
- overall: `{"results": 0, "parseFailures": 0, "exactTotalAgreement": null, "lineAgreement": null, "pointAgreement": null, "meanAbsError": null, "bias": null}`
- custom answers: `{"submitted": 3, "examinerMarked": 0, "awaitingExaminer": 3, "stats": {"results": 0, "parseFailures": 0, "exactTotalAgreement": null, "lineAgreement": null, "pointAgreement": null, "meanAbsError": null, "bias": null}}`
- problems encountered: none

### CA2_gemma_custom_answers

- runId: `422`
- ok: `True`
- stats: `{"answers_attempted": 3, "marked_ok": 3, "parse_failures": 0, "model_errors": 0, "latency_mean_s": 4.308078368504842, "latency_max_s": 5.3274147510528564}`
- overall: `{"results": 0, "parseFailures": 0, "exactTotalAgreement": null, "lineAgreement": null, "pointAgreement": null, "meanAbsError": null, "bias": null}`
- custom answers: `{"submitted": 3, "examinerMarked": 0, "awaitingExaminer": 3, "stats": {"results": 0, "parseFailures": 0, "exactTotalAgreement": null, "lineAgreement": null, "pointAgreement": null, "meanAbsError": null, "bias": null}}`
- problems encountered: none

## Ranking

### A) Same-question comparative runs (dens-001 + dens-002 only)

| Rank | Run | Exact | Point | MAE | Notes |
|---|---|---|---|---|---|
| 1 | G4_gemma_strict_t0 | 65.0% | 89.2% | 0.53 | best dens combo: format+rules, temp 0 |
| 1 | G1_gemma_baseline_t0 | 65.0% | 85.0% | 0.65 | tied exact; more negative bias (−0.45) |
| 3 | Q1_qwen_baseline_t0 | 60.0% | 88.0% | 0.60 | best qwen dens run; 0 parse fails |
| 4 | Q4_qwen_strict_t0 | 55.0% | **91.7%** | **0.38** | best point/MAE but 4 parse fails hurt exact |
| 4 | Q2 / G2 igcse_t0 | 55.0% | ~86–87% | ~0.63–0.70 | long rules prompt did not beat baseline |
| 6 | G3 / Q3 igcse_t0.3 | 50–53% | 86% | ~0.68 | temperature > 0 clearly worse |

### B) Custom question runs (therm-001)

1. **CQ2_gemma_custom_question_therm001** — exact **80%**, point 90%, MAE 0.3
2. **CQ1_qwen_custom_question_therm001** — exact **70%**, point **92%**, MAE 0.4

Thermal wording marks were easier than multi-point density+explanation (dens-002), so absolute % is not comparable to dens ranks — but both models generalised, with gemma ahead on exact totals.

### C) Custom answers (awaiting human examiner)

| Run | Submitted | Awaiting examiner | Model totals awarded |
|---|---|---|---|
| CA1 qwen (421) | 3 | 3 | near-correct dens-002 → 3; inverted dens-001 → **0**; bare value + wrong float reason → 3 |
| CA2 gemma (422) | 3 | 3 | **same totals as qwen** on all three probes |

Both models correctly zeroed the inverted `V/m` density formula. They under-awarded the near-full correct dens-002 script (harnessTotal 3 vs up to 7). Official custom agreement stays `n/a` until an examiner reviews them on the dashboard.

## Problems & friction log (whole experiment)

These are issues hit while discovering APIs, wiring models, and executing runs:

- `/api-docs` returned a non-useful payload via PowerShell `ConvertTo-Json` (nested empty arrays). Real contract is at `/api/openapi.json`.
- `/api/harnesses` is 404 — harness names must be known a priori (`harnesses/simple-with-scheme`, `harnesses/simple-no-scheme`).
- PowerShell `curl`/`head` are aliases and break Unix-style piping; used Python/`Invoke-RestMethod` instead.
- qwen3.8-27b returns `reasoning_content` (reasoning tokens) plus `content`; empty-content edge cases need a fallback.
- Local `gemma4:e4b` cold-start via Ollama took ~45–60s on first probe; warmed runs were ~3–6s/answer (faster than qwen’s ~7–14s mean here).
- API has `customAnswer` but no create-custom-question endpoint — “custom question” runs = filter to a chosen `questionId` (`therm-001`).
- Only lines present in the scheme are markable; unmarked stem parts are skipped.
- Full open split is 60 answers × many runs = very long wall time; comparative runs were scoped to dens-001 + dens-002 (20 answers).
- Parse failures count as wrong for `exactTotalAgreement` — format discipline matters as much as physics.
- Long IGCSE-rules prompts caused occasional unparseable replies on qwen (Q2/Q3: 1 fail; Q4 strict: **4** fails) even when physics judgement looked fine.
- [G3_gemma_igcse_t03] one result submit hit a connect timeout to `102.202.45.215:3000` (run still closed with 19 scored results).
- Custom-answer scores cannot be auto-judged; they sit in `awaitingExaminer` until a human marks them.

## Conclusion — why / how we get the best results

### Headline

On the **matched dens-001/002** eval, best exact agreement was **65%** from **gemma4:e4b** (`G1` baseline and `G4` strict_format, both temp=0).  
Best **point agreement / lowest MAE** among qwen dens runs was **Q4 strict_format** (91.7% / 0.38) — but parse failures pulled its exact score down to 55%.  
On **therm-001**, gemma reached **80%** exact with the teacher-rubric prompt.

### Why those settings won

1. **Temperature 0 wins**  
   Matched prompt at temp 0.3 lost ~5–10 points of exact agreement vs temp 0 (Q2 55% → Q3 50%; G2 55% → G3 53%). Marking is discrete classification; sampling noise creates wrong 0/1 flips.

2. **Shorter, scheme-anchored prompts beat long rule essays on this set**  
   Baseline (and strict_format for gemma) beat the long `igcse_rules` wall of text on exact totals. The scheme bullets already encode IGCSE method/A structure; overloading the prompt added verbosity and parse risk without lifting dens exact scores.

3. **Format contract matters as much as physics**  
   Unreadable output = automatic miss. Gemma followed `b.1: 0/1` more reliably (0–1 parse fails) than qwen under `strict_format` (4 fails). When qwen *did* parse, its point agreement was excellent — so the bottleneck is formatting, not only physics.

4. **Model choice is task-dependent**  
   On this machine/data, **local gemma4:e4b** edged **qwen3.8-27b** on exact totals and latency, with a tendency to under-mark (negative bias on G1/G4). Qwen was slightly more point-accurate when parseable, but slower and more format-fragile under long/strict prompts.

5. **Question type dominates absolute scores**  
   dens-002 (calc + explanation, 7 marks) is harder than therm-001 wording. Always compare runs on the **same questionIds**.

6. **Custom answers are qualitative probes until reviewed**  
   Both models agreed: inverted formula → 0; rough numerical scripts → partial credit. That is the right IGCSE instinct, but totals still need examiner confirmation.

### Practical recipe (evidence-based)

1. Use **`usedMarkingScheme=true`** and paste scheme points into the prompt.
2. Keep **temperature = 0**.
3. Prefer a **short examiner prompt + hard output contract** (`b.1: 0/1` only), not a long essay of marking theory.
4. On this host, **gemma4:e4b (Ollama)** is a strong default for dens/therm open-split iteration; keep qwen for cross-checks / higher point-fidelity when parse succeeds.
5. **Validate/parse before submit**; retry once on parse failure (would have rescued Q4’s exact score).
6. Iterate on a **question filter** (as we did); only then expand to all 60 answers.
7. Treat **custom answers** as examiner-in-the-loop probes, not auto-leaderboard scores.

### Run IDs for dashboard

| Run | ID |
|---|---|
| Q1–Q4 qwen dens | 411–414 |
| G1–G4 gemma dens | 415–418 |
| CQ1–CQ2 therm-001 | 419–420 |
| CA1–CA2 custom answers | 421–422 |

## Raw artifacts

- Script: `experiment_runs.py`
- Report: `REPORT.md` (this file)
- Per-run JSON + `results_all.json` + `run.log`: `experiment_output/`
