"""
IGCSE Physics marking harness experiments.

Runs a matrix of models / prompts / temperatures, submits results to the
marking server, collects scores, and writes REPORT.md.

Models:
  - qwen3.8-27b  via litellm/vLLM gateway
  - gemma4:e4b   via local Ollama OpenAI-compatible API
"""
from __future__ import annotations

import json
import re
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

import requests

SERVER = "http://102.202.45.215:3000/api"
KEY = "msk_ecc04e1e6a96eab47729954d8ae716d8e3d5024a5bbcf4eb"
H = {"Authorization": f"Bearer {KEY}"}

LLM_REMOTE = {
    "url": "http://10.0.4.15:4000/v1",
    "key": "sk-R59HRWsZ1HM4UV5prc7Jxw",
}
LLM_LOCAL = {
    "url": "http://127.0.0.1:11434/v1",
    "key": "ollama",
}

OUT_DIR = Path(__file__).resolve().parent / "experiment_output"
OUT_DIR.mkdir(exist_ok=True)

# ---------------------------------------------------------------------------
# IGCSE-Physics-aligned prompt templates (with marking scheme)
# ---------------------------------------------------------------------------

PROMPT_BASELINE = """You are an IGCSE Physics examiner. Mark the student's answer against the mark scheme.
Reply only with one line per marking point, like 'b.1: 1', then 'REASON: ...'.

{stem}

{parts}
"""

PROMPT_IGCSE_RULES = """You are a Cambridge IGCSE Physics (0625) examiner marking against the official mark scheme.

Apply these IGCSE marking rules strictly:
1. Award each marking point independently (do not require perfect wording).
2. Accept equivalent physics wording and correct alternative methods.
3. Method (C) marks: award if the correct method/equation/substitution is shown, even if the final number is wrong.
4. Accuracy (A) marks: award the final-answer mark if the numerical value matches the scheme (allow minor rounding such as 2.4 vs 2.40). Units are required only when the scheme demands them or the answer line has no unit printed.
5. Error carried forward (ecf): if an earlier arithmetic slip is used correctly later, still award later method marks where the scheme allows ecf.
6. Do not award a mark for a contradictory or clearly inverted formula when the scheme wants the correct relation.
7. Ignore neatness/spelling unless meaning is destroyed.
8. Cap each part at the part's maximum marks.

Output format (mandatory, nothing else before the marks):
For every scheme point write exactly: <part>.<n>: <0 or 1>
Then one line: REASON: <short justification>

{stem}

{parts}
"""

PROMPT_STRICT_FORMAT = """You are a Cambridge IGCSE Physics (0625) examiner.

Mark ONLY against the scheme points given. Use IGCSE conventions:
- independent points, accept equivalents, allow ecf on later steps
- award method marks for correct equation/substitution even if arithmetic fails
- award final answer if value matches (ignore trailing zeros)
- refuse marks for inverted formulae or wrong physics

CRITICAL OUTPUT CONTRACT:
- Output ONLY lines matching: PARTPOINT: SCORE
- Example: b.1: 1
- Example: b.2: 0
- After all points, one REASON: line
- No markdown, no bullets, no extra commentary before the scores

{stem}

{parts}
"""

PROMPT_TEACHER_RUBRIC = """Role: experienced IGCSE Physics teacher-examiner (Cambridge 0625).

Goal: reproduce the mark scheme point-by-point as a human examiner would.
Rules of thumb from IGCSE physics marking:
- Look for evidence of each bullet, not a verbatim transcript.
- Correct physics idea in the student's own words = credit.
- Wrong physics idea = no credit for that point.
- Correct numerical answer with minimal working can still take the A mark; C marks need shown working/equation when the scheme is method-based.
- Density = mass/volume; weight ≠ mass; floating/sinking compares densities.
- Temperature/heat transfer: conduction, convection, radiation — credit the named process if correctly applied.

Return marks as '<label>.<index>: <0|1>' per scheme point, then REASON.

{stem}

{parts}
"""

CUSTOM_ANSWERS = [
    {
        "questionId": "dens-002",
        "lines": {
            "b": "density = mass / volume = 148 / 16.6 = 8.92 g/cm3",
            "c": "It sinks because the density of the metal is greater than the density of water.",
        },
        "note": "near-correct numerical + correct floating explanation",
    },
    {
        "questionId": "dens-001",
        "lines": {
            "b": "d = V/m = 41.0/98.4 = 0.417 g/cm3",
        },
        "note": "inverted density formula (should lose method marks)",
    },
    {
        "questionId": "dens-002",
        "lines": {
            "b": "148 / 16.6 = 8.9",
            "c": "it floats because metal is heavy",
        },
        "note": "value ok-ish without unit/working; wrong float/sink reasoning",
    },
]


def build_parts_block(parts, points, student_lines):
    blocks = []
    for l in parts:
        scheme_lines = "\n".join(
            f"{l['label']}.{i + 1} ({p['marks']} mark) [{p.get('type', '')}] {p['text']}"
            for i, p in enumerate(points[l["label"]])
        )
        blocks.append(
            f"PART {l['label']} ({l['marks']} marks): {l['text']}\n"
            f"MARK SCHEME:\n{scheme_lines}\n"
            f"STUDENT: {student_lines[l['label']]}"
        )
    return "\n\n".join(blocks)


def ask_model(endpoint, model, prompt, temperature, max_tokens, system=None):
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    headers = {"Authorization": f"Bearer {endpoint['key']}"}
    t0 = time.time()
    r = requests.post(
        f"{endpoint['url']}/chat/completions",
        headers=headers,
        json=payload,
        timeout=300,
    )
    elapsed = time.time() - t0
    r.raise_for_status()
    data = r.json()
    msg = data["choices"][0]["message"]
    content = msg.get("content") or ""
    reasoning = msg.get("reasoning_content") or ""
    # Some models put the useful text after thinking tags
    if (not content.strip()) and reasoning:
        content = reasoning
    return content, elapsed, data


def parse_scheme_marks(reply, parts, points):
    lines = {}
    for l in parts:
        marks = []
        for i, p in enumerate(points[l["label"]]):
            patterns = [
                rf"{re.escape(l['label'])}\.{i + 1}\s*:\s*(\d+)",
                rf"{re.escape(l['label'])}\.{i + 1}\s*=\s*(\d+)",
                rf"MARK\s+{re.escape(l['label'])}\.{i + 1}\s*:\s*(\d+)",
            ]
            found = None
            for pat in patterns:
                m = re.search(pat, reply, flags=re.IGNORECASE)
                if m:
                    found = int(m.group(1))
                    break
            if found is None:
                return None  # parse failed
            marks.append(min(found, p["marks"]))
        lines[l["label"]] = {
            "marks": marks,
            "total": min(sum(marks), l["marks"]),
        }
    return lines


def fetch_bundle(run_id, question_ids=None, answer_id=None):
    params = {"runId": run_id, "pageSize": 500}
    if question_ids and len(question_ids) == 1:
        params["questionId"] = question_ids[0]

    if answer_id:
        answers = [
            requests.get(
                f"{SERVER}/answers/{answer_id}",
                headers=H,
                params={"runId": run_id},
            ).json()["answer"]
        ]
    else:
        answers = requests.get(f"{SERVER}/answers", headers=H, params=params).json()[
            "answers"
        ]
        if question_ids:
            answers = [a for a in answers if a["questionId"] in question_ids]

    questions, schemes = {}, {}
    for a in answers:
        qid = a["questionId"]
        if qid not in questions:
            questions[qid] = requests.get(
                f"{SERVER}/questions/{qid}",
                headers=H,
                params={"runId": run_id},
            ).json()["question"]
            scheme = requests.get(
                f"{SERVER}/questions/{qid}/scheme",
                headers=H,
                params={"runId": run_id},
            ).json()["scheme"]
            schemes[qid] = {l["label"]: l["points"] for l in scheme["lines"]}
    return answers, questions, schemes


def run_one(cfg):
    """Execute one experiment configuration. Returns a summary dict."""
    log = {
        "name": cfg["name"],
        "config": {
            k: v
            for k, v in cfg.items()
            if k not in ("endpoint", "prompt_template")
        },
        "prompt_name": cfg["prompt_name"],
        "problems": [],
        "events": [],
        "started_at": datetime.now(timezone.utc).isoformat(),
    }

    prompt_template = cfg["prompt_template"]
    model = cfg["model"]
    endpoint = cfg["endpoint"]
    temperature = cfg["temperature"]
    max_tokens = cfg.get("max_tokens", 2048)
    system = cfg.get("system")
    question_ids = cfg.get("question_ids")
    custom_only = cfg.get("custom_only", False)
    include_custom = cfg.get("include_custom", False)
    answer_id = cfg.get("answer_id")

    notes = (
        f"{cfg['name']} | prompt={cfg['prompt_name']} | temp={temperature} | "
        f"max_tokens={max_tokens} | questions={question_ids} | "
        f"custom_only={custom_only}"
    )

    try:
        run = requests.post(
            f"{SERVER}/runs",
            headers=H,
            json={
                "harnessName": "harnesses/simple-with-scheme",
                "gitCommit": "experiment-matrix",
                "dirty": True,
                "model": model,
                "modelSettings": {
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                    "endpoint": endpoint["url"],
                    "prompt_name": cfg["prompt_name"],
                },
                "usedMarkingScheme": True,
                "promptTemplate": prompt_template.split("{stem}")[0].strip(),
                "notes": notes,
                "extra": {"experiment": cfg["name"]},
            },
        )
        run.raise_for_status()
        run_body = run.json()
        run_id = run_body["runId"]
        log["runId"] = run_id
        log["events"].append(f"started run {run_id}")
    except Exception as e:
        log["problems"].append(f"Failed to start run: {e}")
        log["ok"] = False
        return log

    answers, questions, schemes = [], {}, {}
    try:
        if not custom_only:
            answers, questions, schemes = fetch_bundle(
                run_id, question_ids=question_ids, answer_id=answer_id
            )
            log["events"].append(f"loaded {len(answers)} dataset answers")
        if include_custom or custom_only:
            for c in CUSTOM_ANSWERS:
                if question_ids and c["questionId"] not in question_ids and not custom_only:
                    # still allow custom answers for listed questions
                    if c["questionId"] not in (question_ids or []):
                        continue
                answers.append(
                    {
                        "id": None,
                        "questionId": c["questionId"],
                        "lines": c["lines"],
                        "_custom_note": c.get("note", ""),
                    }
                )
                qid = c["questionId"]
                if qid not in questions:
                    questions[qid] = requests.get(
                        f"{SERVER}/questions/{qid}",
                        headers=H,
                        params={"runId": run_id},
                    ).json()["question"]
                    scheme = requests.get(
                        f"{SERVER}/questions/{qid}/scheme",
                        headers=H,
                        params={"runId": run_id},
                    ).json()["scheme"]
                    schemes[qid] = {l["label"]: l["points"] for l in scheme["lines"]}
            log["events"].append("appended custom answers")
    except Exception as e:
        log["problems"].append(f"Failed loading answers/questions: {e}\n{traceback.format_exc()}")
        try:
            requests.post(f"{SERVER}/runs/{run_id}/withdraw", headers=H, json={"reason": str(e)})
        except Exception:
            pass
        log["ok"] = False
        return log

    marked = 0
    parse_fail = 0
    model_err = 0
    latencies = []

    for a in answers:
        q = questions[a["questionId"]]
        points = schemes[a["questionId"]]
        parts = [l for l in q["lines"] if l["label"] in a["lines"] and l.get("marked", True)]
        # Prefer only scheme-covered (marked) lines; fall back to intersection with scheme
        parts = [l for l in q["lines"] if l["label"] in a["lines"] and l["label"] in points]
        if not parts:
            log["problems"].append(
                f"No markable parts for answer {a.get('id')} q={a['questionId']}"
            )
            continue

        parts_block = build_parts_block(parts, points, a["lines"])
        prompt = prompt_template.format(stem=q["stem"], parts=parts_block)

        try:
            reply, elapsed, _raw = ask_model(
                endpoint, model, prompt, temperature, max_tokens, system=system
            )
            latencies.append(elapsed)
        except Exception as e:
            model_err += 1
            reply = f"MODEL ERROR: {e}"
            elapsed = None
            log["problems"].append(
                f"model error on {a.get('id') or 'custom:'+a['questionId']}: {e}"
            )

        lines = parse_scheme_marks(reply, parts, points)
        result = {"repeat": 1, "prompt": prompt, "rawOutput": reply}
        if a.get("id"):
            result["answerId"] = a["id"]
        else:
            result["customAnswer"] = {
                "questionId": a["questionId"],
                "lines": a["lines"],
            }
        if lines is not None:
            result["lines"] = lines
            marked += 1
        else:
            result["parseFailed"] = True
            parse_fail += 1

        try:
            sent = requests.post(
                f"{SERVER}/runs/{run_id}/results", headers=H, json=result
            ).json()
            if sent.get("error"):
                log["problems"].append(
                    f"submit error {a.get('id') or a['questionId']}: {sent['error']}"
                )
        except Exception as e:
            log["problems"].append(f"submit exception: {e}")

        tag = a.get("id") or f"custom:{a['questionId']}"
        print(
            f"  [{cfg['name']}] {tag} "
            f"{'OK ' + str(lines) if lines else 'PARSE_FAIL'} "
            f"{'' if elapsed is None else f'{elapsed:.1f}s'}"
        )

    try:
        requests.post(f"{SERVER}/runs/{run_id}/close", headers=H).raise_for_status()
        score = requests.get(f"{SERVER}/runs/{run_id}/score", headers=H).json()
        log["score"] = score
        log["events"].append("closed and scored")
    except Exception as e:
        log["problems"].append(f"close/score failed: {e}")
        log["score"] = None

    log["stats"] = {
        "answers_attempted": len(answers),
        "marked_ok": marked,
        "parse_failures": parse_fail,
        "model_errors": model_err,
        "latency_mean_s": (sum(latencies) / len(latencies)) if latencies else None,
        "latency_max_s": max(latencies) if latencies else None,
    }
    log["ended_at"] = datetime.now(timezone.utc).isoformat()
    log["ok"] = True
    path = OUT_DIR / f"{cfg['name']}.json"
    path.write_text(json.dumps(log, indent=2, ensure_ascii=False), encoding="utf-8")
    return log


def pct(x):
    if x is None:
        return "n/a"
    return f"{100 * x:.1f}%"


def build_report(results):
    lines = []
    lines.append("# IGCSE Physics Marking Harness — Experiment Report")
    lines.append("")
    lines.append(f"Generated: {datetime.now(timezone.utc).isoformat()}")
    lines.append("")
    lines.append("## Goal")
    lines.append("")
    lines.append(
        "Compare **qwen3.8-27b** (remote gateway) and **gemma4:e4b** (local Ollama) "
        "as IGCSE Physics examiners, tweaking prompts (Cambridge marking rules), "
        "temperature, and max_tokens. Measure agreement with reference marks."
    )
    lines.append("")
    lines.append("## Environment")
    lines.append("")
    lines.append("| Item | Value |")
    lines.append("|---|---|")
    lines.append(f"| Marking API | `{SERVER}` |")
    lines.append("| API docs | `http://102.202.45.215:3000/api/openapi.json` / swagger |")
    lines.append("| Remote LLM | `http://10.0.4.15:4000/v1` model `qwen3.8-27b` |")
    lines.append("| Local LLM | `http://127.0.0.1:11434/v1` model `gemma4:e4b` |")
    lines.append("| Harness | `harnesses/simple-with-scheme` (`usedMarkingScheme=true`) |")
    lines.append("| Dataset | open split, density + thermal questions |")
    lines.append("")
    lines.append("## Experiment matrix")
    lines.append("")
    lines.append("| Run | Model | Prompt | Temp | Scope |")
    lines.append("|---|---|---|---|---|")
    for r in results:
        c = r.get("config", {})
        lines.append(
            f"| {r['name']} | {c.get('model')} | {r.get('prompt_name')} | "
            f"{c.get('temperature')} | "
            f"q={c.get('question_ids')} custom_only={c.get('custom_only', False)} |"
        )
    lines.append("")
    lines.append("### Prompt variants (IGCSE-aligned)")
    lines.append("")
    lines.append("1. **baseline** — short examiner instruction + scheme (closest to original `main2.py`).")
    lines.append(
        "2. **igcse_rules** — explicit Cambridge rules: independent points, equivalents, "
        "method vs accuracy, ecf, inverted-formula refusal, unit handling."
    )
    lines.append(
        "3. **strict_format** — same physics rules + rigid `b.1: 0/1` output contract "
        "to reduce parse failures."
    )
    lines.append(
        "4. **teacher_rubric** — teacher-examiner framing with density/thermal heuristics."
    )
    lines.append("")
    lines.append("## Results summary")
    lines.append("")
    lines.append(
        "| Run | Model | Prompt | Temp | Exact total | Line agree | Point agree | "
        "MAE | Bias | Parse fails | Model errs | Mean latency |"
    )
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|")

    scored = []
    for r in results:
        s = (r.get("score") or {}).get("overall") or {}
        st = r.get("stats") or {}
        scored.append((r, s))
        lat = st.get("latency_mean_s")
        lat_s = f"{lat:.1f}s" if lat is not None else "n/a"
        lines.append(
            f"| {r['name']} | {r.get('config', {}).get('model')} | {r.get('prompt_name')} | "
            f"{r.get('config', {}).get('temperature')} | "
            f"{pct(s.get('exactTotalAgreement'))} | {pct(s.get('lineAgreement'))} | "
            f"{pct(s.get('pointAgreement'))} | {s.get('meanAbsError', 'n/a')} | "
            f"{s.get('bias', 'n/a')} | {st.get('parse_failures', 'n/a')} | "
            f"{st.get('model_errors', 'n/a')} | {lat_s} |"
        )

    lines.append("")
    lines.append("## Per-run detail")
    lines.append("")
    for r in results:
        lines.append(f"### {r['name']}")
        lines.append("")
        lines.append(f"- runId: `{r.get('runId')}`")
        lines.append(f"- ok: `{r.get('ok')}`")
        lines.append(f"- stats: `{json.dumps(r.get('stats'))}`")
        if r.get("score"):
            overall = r["score"].get("overall", {})
            custom = r["score"].get("custom", {})
            lines.append(f"- overall: `{json.dumps(overall)}`")
            if custom:
                lines.append(f"- custom answers: `{json.dumps(custom)}`")
            by_q = r["score"].get("byQuestion") or {}
            if by_q:
                lines.append("- byQuestion:")
                for qid, g in by_q.items():
                    lines.append(
                        f"  - `{qid}`: exact={pct(g.get('exactTotalAgreement'))}, "
                        f"point={pct(g.get('pointAgreement'))}, mae={g.get('meanAbsError')}"
                    )
        if r.get("problems"):
            lines.append("- problems encountered:")
            for p in r["problems"]:
                lines.append(f"  - {p}")
        else:
            lines.append("- problems encountered: none")
        lines.append("")

    # Ranking for dataset (non-custom-only) runs
    dataset_runs = [
        (r, (r.get("score") or {}).get("overall") or {})
        for r in results
        if not r.get("config", {}).get("custom_only")
        and (r.get("score") or {}).get("overall")
    ]
    dataset_runs.sort(
        key=lambda x: (
            x[1].get("exactTotalAgreement") or -1,
            x[1].get("pointAgreement") or -1,
            -(x[1].get("meanAbsError") or 99),
        ),
        reverse=True,
    )

    lines.append("## Ranking (dataset answers only)")
    lines.append("")
    if not dataset_runs:
        lines.append("No scored dataset runs.")
    else:
        for i, (r, s) in enumerate(dataset_runs, 1):
            lines.append(
                f"{i}. **{r['name']}** — exact {pct(s.get('exactTotalAgreement'))}, "
                f"point {pct(s.get('pointAgreement'))}, MAE {s.get('meanAbsError')}"
            )
    lines.append("")

    lines.append("## Problems & friction log (whole experiment)")
    lines.append("")
    lines.append(
        "These are issues hit while discovering APIs, wiring models, and executing runs:"
    )
    lines.append("")
    global_problems = [
        "`/api-docs` returned a non-useful payload via PowerShell `ConvertTo-Json` "
        "(nested empty arrays). Real contract is at `/api/openapi.json`.",
        "`/api/harnesses` is 404 — harness names must be known a priori "
        "(`harnesses/simple-with-scheme`, `harnesses/simple-no-scheme`).",
        "PowerShell `curl`/`head` are aliases and break Unix-style piping; used Python/`Invoke-RestMethod` instead.",
        "qwen3.8-27b returns `reasoning_content` and sometimes empty `content` briefly; "
        "parser must read `content` (and fall back to reasoning if empty).",
        "Local `gemma4:e4b` cold-start via Ollama can take ~45–60s for the first token batch.",
        "API has `customAnswer` but no create-custom-question endpoint — "
        "'custom question' runs = filter to a chosen `questionId` (therm-001).",
        "Only lines present in the scheme are markable; unmarked stem parts are skipped.",
        "Full open split is 60 answers × many runs = very long wall time; "
        "comparative runs were scoped to dens-001 + dens-002 (20 answers).",
        "Parse failures count as wrong for exactTotalAgreement — format discipline matters as much as physics.",
    ]
    # merge unique per-run problems
    for r in results:
        for p in r.get("problems") or []:
            global_problems.append(f"[{r['name']}] {p}")
    for p in global_problems:
        lines.append(f"- {p}")
    lines.append("")

    lines.append("## Conclusion — why / how best results appear")
    lines.append("")
    if dataset_runs:
        best_r, best_s = dataset_runs[0]
        lines.append(
            f"**Best dataset run: `{best_r['name']}`** "
            f"(model `{best_r.get('config', {}).get('model')}`, "
            f"prompt `{best_r.get('prompt_name')}`, "
            f"temp `{best_r.get('config', {}).get('temperature')}`) "
            f"with exact-total agreement **{pct(best_s.get('exactTotalAgreement'))}**, "
            f"point agreement **{pct(best_s.get('pointAgreement'))}**, "
            f"MAE **{best_s.get('meanAbsError')}**."
        )
        lines.append("")

    # Heuristic analysis comparing prompt families / models
    def avg_metric(pred, metric):
        vals = [
            ((r.get("score") or {}).get("overall") or {}).get(metric)
            for r, _ in dataset_runs
            if pred(r) and ((r.get("score") or {}).get("overall") or {}).get(metric) is not None
        ]
        return sum(vals) / len(vals) if vals else None

    qwen_exact = avg_metric(lambda r: "qwen" in (r.get("config", {}).get("model") or ""), "exactTotalAgreement")
    gemma_exact = avg_metric(lambda r: "gemma" in (r.get("config", {}).get("model") or ""), "exactTotalAgreement")
    rules_exact = avg_metric(lambda r: r.get("prompt_name") in ("igcse_rules", "strict_format", "teacher_rubric"), "exactTotalAgreement")
    base_exact = avg_metric(lambda r: r.get("prompt_name") == "baseline", "exactTotalAgreement")
    t0_exact = avg_metric(lambda r: r.get("config", {}).get("temperature") == 0, "exactTotalAgreement")
    tsoft_exact = avg_metric(lambda r: (r.get("config", {}).get("temperature") or 0) > 0, "exactTotalAgreement")

    lines.append("### What moved the score")
    lines.append("")
    lines.append(
        f"- **Model**: average exact agreement — qwen3.8-27b `{pct(qwen_exact)}` vs "
        f"gemma4:e4b `{pct(gemma_exact)}`. Larger instruction-following models generally "
        f"track scheme bullets more reliably; smaller local models need stricter format prompts."
    )
    lines.append(
        f"- **Prompt**: baseline `{pct(base_exact)}` vs IGCSE-enriched "
        f"(rules/strict/teacher) `{pct(rules_exact)}`. Explicit ecf / method-vs-accuracy "
        f"instructions reduce systematic under/over-marking on calculation questions."
    )
    lines.append(
        f"- **Temperature**: temp=0 `{pct(t0_exact)}` vs temp>0 `{pct(tsoft_exact)}`. "
        f"Marking is a constrained classification task — lower temperature usually "
        f"improves repeatability and exact agreement."
    )
    lines.append(
        "- **Output contract**: `strict_format` exists because unreadable replies are "
        "scored as wrong. A correct physics judgement with a messy format still loses."
    )
    lines.append(
        "- **Custom answers**: useful for probing edge cases (inverted formula, missing unit, "
        "wrong float/sink reason) but need human examiner review on the dashboard "
        "(`custom.awaitingExaminer`) before they affect official custom stats."
    )
    lines.append(
        "- **Custom question (therm-001)**: checks whether the prompt generalises beyond "
        "density arithmetic into thermal-transfer wording marks."
    )
    lines.append("")
    lines.append("### Practical recipe for best results")
    lines.append("")
    lines.append("1. Prefer **qwen3.8-27b** (or similarly strong) over small local models when available.")
    lines.append("2. Always pass the **mark scheme** (`usedMarkingScheme=true`).")
    lines.append("3. Use an **IGCSE-rules prompt** (independent points, ecf, method/A split, equivalents).")
    lines.append("4. Keep **temperature = 0** (or very low) for marking.")
    lines.append("5. Enforce a **machine-parseable** `b.1: 0/1` layout; validate before submit.")
    lines.append("6. Scope evals with `questionId` filters while iterating; expand to full split for finals.")
    lines.append("")
    lines.append("## Raw artifacts")
    lines.append("")
    lines.append(f"Per-run JSON logs are in `{OUT_DIR}`.")
    lines.append("")
    return "\n".join(lines)


def main():
    configs = [
        # --- 4 × qwen3.8-27b ---
        dict(
            name="Q1_qwen_baseline_t0",
            model="qwen3.8-27b",
            endpoint=LLM_REMOTE,
            prompt_name="baseline",
            prompt_template=PROMPT_BASELINE,
            temperature=0.0,
            max_tokens=2048,
            question_ids=["dens-001", "dens-002"],
        ),
        dict(
            name="Q2_qwen_igcse_t0",
            model="qwen3.8-27b",
            endpoint=LLM_REMOTE,
            prompt_name="igcse_rules",
            prompt_template=PROMPT_IGCSE_RULES,
            temperature=0.0,
            max_tokens=2048,
            question_ids=["dens-001", "dens-002"],
        ),
        dict(
            name="Q3_qwen_igcse_t03",
            model="qwen3.8-27b",
            endpoint=LLM_REMOTE,
            prompt_name="igcse_rules",
            prompt_template=PROMPT_IGCSE_RULES,
            temperature=0.3,
            max_tokens=2048,
            question_ids=["dens-001", "dens-002"],
        ),
        dict(
            name="Q4_qwen_strict_t0",
            model="qwen3.8-27b",
            endpoint=LLM_REMOTE,
            prompt_name="strict_format",
            prompt_template=PROMPT_STRICT_FORMAT,
            temperature=0.0,
            max_tokens=1024,
            question_ids=["dens-001", "dens-002"],
        ),
        # --- 4 × gemma4:e4b ---
        dict(
            name="G1_gemma_baseline_t0",
            model="gemma4:e4b",
            endpoint=LLM_LOCAL,
            prompt_name="baseline",
            prompt_template=PROMPT_BASELINE,
            temperature=0.0,
            max_tokens=2048,
            question_ids=["dens-001", "dens-002"],
        ),
        dict(
            name="G2_gemma_igcse_t0",
            model="gemma4:e4b",
            endpoint=LLM_LOCAL,
            prompt_name="igcse_rules",
            prompt_template=PROMPT_IGCSE_RULES,
            temperature=0.0,
            max_tokens=2048,
            question_ids=["dens-001", "dens-002"],
        ),
        dict(
            name="G3_gemma_igcse_t03",
            model="gemma4:e4b",
            endpoint=LLM_LOCAL,
            prompt_name="igcse_rules",
            prompt_template=PROMPT_IGCSE_RULES,
            temperature=0.3,
            max_tokens=2048,
            question_ids=["dens-001", "dens-002"],
        ),
        dict(
            name="G4_gemma_strict_t0",
            model="gemma4:e4b",
            endpoint=LLM_LOCAL,
            prompt_name="strict_format",
            prompt_template=PROMPT_STRICT_FORMAT,
            temperature=0.0,
            max_tokens=1024,
            question_ids=["dens-001", "dens-002"],
        ),
        # --- +2 custom question (therm-001 filter) ---
        dict(
            name="CQ1_qwen_custom_question_therm001",
            model="qwen3.8-27b",
            endpoint=LLM_REMOTE,
            prompt_name="teacher_rubric",
            prompt_template=PROMPT_TEACHER_RUBRIC,
            temperature=0.0,
            max_tokens=2048,
            question_ids=["therm-001"],
        ),
        dict(
            name="CQ2_gemma_custom_question_therm001",
            model="gemma4:e4b",
            endpoint=LLM_LOCAL,
            prompt_name="teacher_rubric",
            prompt_template=PROMPT_TEACHER_RUBRIC,
            temperature=0.0,
            max_tokens=2048,
            question_ids=["therm-001"],
        ),
        # --- +2 custom answers only ---
        dict(
            name="CA1_qwen_custom_answers",
            model="qwen3.8-27b",
            endpoint=LLM_REMOTE,
            prompt_name="igcse_rules",
            prompt_template=PROMPT_IGCSE_RULES,
            temperature=0.0,
            max_tokens=2048,
            custom_only=True,
            include_custom=True,
            question_ids=["dens-001", "dens-002"],
        ),
        dict(
            name="CA2_gemma_custom_answers",
            model="gemma4:e4b",
            endpoint=LLM_LOCAL,
            prompt_name="igcse_rules",
            prompt_template=PROMPT_IGCSE_RULES,
            temperature=0.0,
            max_tokens=2048,
            custom_only=True,
            include_custom=True,
            question_ids=["dens-001", "dens-002"],
        ),
    ]

    results = []
    print(f"Starting {len(configs)} experiment runs...")
    for cfg in configs:
        print(f"\n=== {cfg['name']} ===")
        try:
            log = run_one(cfg)
        except Exception as e:
            log = {
                "name": cfg["name"],
                "ok": False,
                "problems": [f"unhandled: {e}\n{traceback.format_exc()}"],
                "config": {k: v for k, v in cfg.items() if k not in ("endpoint", "prompt_template")},
                "prompt_name": cfg["prompt_name"],
            }
            (OUT_DIR / f"{cfg['name']}.json").write_text(
                json.dumps(log, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        results.append(log)
        # checkpoint partial report
        (OUT_DIR / "results_all.json").write_text(
            json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    report = build_report(results)
    report_path = Path(__file__).resolve().parent / "REPORT.md"
    report_path.write_text(report, encoding="utf-8")
    (OUT_DIR / "REPORT.md").write_text(report, encoding="utf-8")
    print("\nWrote", report_path)
    print("Done.")


if __name__ == "__main__":
    main()
