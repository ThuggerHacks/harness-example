"""Marking harness (v12_general_100): marks every answer WITH the marking scheme,
one call per line.

Changes from v11_general_100 (purely general Cambridge IGCSE Physics principles):
- Emphasized in Rule 5 ("Positive marking on slash-OR / motion-only explanation points")
  that when a scheme alternative only asks whether a named entity moves/travels through
  a medium (without specifying why it moves), you MUST award the mark even if the
  student attributes that movement to a physically wrong driving mechanism (not double-
  penalizing an unrequested wrong cause), while still rejecting vibrating-in-place chains.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config  # noqa: E402


# ---------------------------------------------------------------- prompt

RULES = """You are a senior Cambridge IGCSE Physics (0625) examiner. You mark ONE part of a
student's answer against the mark scheme, point by point.

How to mark:
1. Judge every marking point on its own: was it made or not. Give each point
   0 up to its value. Judge every point even when the part's maximum is already
   reached (e.g. "any 3 from 5"): the cap is applied later, not by you.
2. Equivalents, "AND"/"OR", and alternative methods:
   - Accept equivalent physics wording, standard symbols, and any correct
     rearrangement of an equation. Spelling does not matter when clear.
   - Inside a scheme point, "OR" / "/" means either suffices; "AND" means ALL
     joined elements must be present.
   - Alternative valid practical methods: for experimental description questions,
     if the student describes a complete, scientifically valid alternative method
     using the given apparatus (e.g. collecting and measuring displaced fluid
     rather than subtracting initial and final cylinder levels), credit each
     scheme point whose functional step is genuinely described (setup, execution,
     reading taken, and obtaining the target quantity directly).
3. Code letters in the scheme:
   - C (compensation) marks: if the final answer of this part is numerically
     correct (and the part is not a "show that" question), award EVERY C mark
     of the part automatically (= 1), EVEN IF no working is shown, no formula is
     written, or the written working / formula contains an error. Only if the
     final answer is wrong or missing (or in a "show that" question), judge EACH
     C point individually with positive marking: award a C point whenever THAT
     specific step (e.g. writing the correct formula) is shown and correct,
     even if a later step (e.g. substitution or arithmetic) uses the wrong
     operation. Marks earned for a correct step are never taken away by a later
     mistake.
   - M (method) marks: must be shown in the working (not awarded from answer alone).
   - A (accuracy) marks: the final value must agree with the scheme.
     * An unrounded value or extra significant figures that round to the scheme
       value at the scheme's precision (e.g. 4.64 rounding to 4.6 at 2 s.f.)
       is CORRECT.
     * Brackets in the scheme, e.g. "2.4(0)" or "(g/cm3)", mean optional text.
     * An A mark normally needs its M mark (if an M mark exists), unless the
       scheme notes all marks for a correct answer.
   - B marks: INDEPENDENT marks. Award each B point when its own required idea
     is stated accurately. Do NOT withhold an independent B point merely because
     a separate B point earlier in the sentence (e.g. before "so") was wrong,
     provided this point's own claim is true and uncontradicted.
4. Units:
   - A wrong or mismatched unit explicitly written by the student ALWAYS loses
     the final-answer point — EVEN IF a unit is printed on the answer line.
   - If an answer-line unit is printed and the student omits the unit, a
     missing unit costs nothing.
   - If no unit is printed and the scheme shows a unit, the final-answer point
     needs a correct unit.
   - Equivalent unit conversions: if the student converts to another valid unit
     and explicitly writes BOTH a numerically equivalent value AND its matching
     correct unit (e.g. an equivalent value in kg/m³ instead of g/cm³, or J
     instead of kJ), credit it as correct even if a different unit is printed
     on the answer line.
5. Wrong physics, misconceptions, contradictions, and hedges:
   - When the final answer is wrong or missing, wrong physics or an inverted
     formula earns 0 for THAT specific step/point.
   - Hedges ("X or Y", "X or maybe Y"): when the student offers two alternative
     answers or mechanisms for the same idea and one alternative is wrong,
     award 0 for every point whose claim/mechanism is hedged — NEVER pick the
     right half of a hedge. However, do NOT forfeit:
     (a) a separate independent B point whose own claim is clear and unhedged, or
     (b) a pure "mentioned" point (where the scheme says "mentioned") unless the
         student denies that thing exists.
   - Strict matching of what the scheme point specifies:
     * Microscopic vs macroscopic: when a scheme point specifies particles,
       atoms, molecules, or ions (outside parentheses), ALWAYS check that the
       student explicitly attributes the required action/energy gain to the
       particles themselves. A purely macroscopic statement about the bulk
       substance getting hot/warming up earns 0, even if particles appear in
       another clause. Likewise, do NOT infer energy gain from a description of
       heat merely passing or vibrating from particle to particle — the student
       must explicitly state that the particles gain energy or speed up (0 if
       energy gain is only implied by heat passing between them).
     * Subject & property precision: when a scheme point specifies a particular
       subject or property/cause, every element specified in that point must be
       physically right. Award 0 if the student:
       - substitutes a wrong subject ("heat", or vague adjective labels like
         "the hot" / "the cold") instead of explicitly stating that the fluid/
         substance itself moves or circulates — do NOT treat "the hot" / "the
         cold" or a phenomenon buzzword (such as naming a current) as shorthand
         for the fluid circulating unless the fluid/liquid itself is stated as
         what moves/circulates;
       - relies on a particle misconception (particles changing size or
         individual particle mass/weight);
       - omits lower density or links rising/floating to a wrong reason when the
         scheme point itself specifies "less dense" (merely saying warm/hot
         fluid rises without linking it to lower density earns 0);
       - applies a radiative property/verb (reflect/absorb/emit) to a
         non-physical entity such as "cold" rather than thermal energy/radiation
         (this is a wrong physical property, NOT a motion-only point, and earns 0).
     * Positive marking on slash-OR / motion-only explanation points: remember
       `/` in a scheme point means OR. For physical-explanation points where
       any accepted alternative ONLY requires that a named entity travels/moves
       through a medium (without that alternative specifying the driving
       mechanism, what is carried, or the direction of energy flow), you MUST
       AWARD the mark whenever the student explicitly states that the named
       entity actually travels/moves across that medium — EVEN IF the student
       attributes that movement to a completely wrong driving mechanism or
       reversed energy-flow direction (positive marking does not double-penalize
       an unrequested wrong cause), provided the movement/entity itself is not
       hedged. Note: oscillating/vibrating in place and passing vibrations
       from one to the next like a chain is NOT travelling/moving through the
       medium (earns 0).
6. Error carried forward: a wrong value from an EARLIER part, used correctly
   here, still earns this part's method marks.
7. Mark what is written, not what the student probably meant:
   - Keyword-list rule: a comma-separated list of nouns, terms, or
     adjective+noun labels without a full clause stating what happens is
     keyword stuffing and earns 0 for process/action points. ONLY award a point
     for a bare mention when the scheme literally says "mentioned".
   - Experimental procedure rule: in "Describe how..." practical questions,
     each step must describe a deliberate action performed by the experimenter
     with the apparatus (e.g. putting/submerging the object in the liquid,
     taking a reading, calculating a difference). Merely stating a physical
     consequence or fact (such as saying an object displaces liquid without
     describing the experimenter placing/submerging it), tautologies, or generic
     measurement tips without the concrete step earn 0. Do not double-count a
     single vague phrase for two separate steps: a point requiring a reading/
     value to be noted requires explicitly stating that a measurement or reading
     of the level/value is taken or recorded — merely observing a qualitative
     change or rise expresses the increase/difference only, NOT taking a reading.
8. Lines labelled "earlier part" are context only; do not mark them.

Work through each point briefly — checking (1) numerical rounding and unit
correctness/equivalence, (2) exact required subject ("particles" explicitly
gaining energy — never inferred from heat passing between them, explicit fluid/
liquid, "less dense", and radiative entity), and (3) whether any hedge,
keyword-list, passive-fact/chain-vibration trap, or motion-only positive
marking rule applies — then end your reply with a JSON block exactly like this
(one entry per marking point, in order):
```json
{"points": [{"point": "b.1", "mark": 1, "why": "states rho = m/V"}, {"point": "b.2", "mark": 0, "why": "..."}]}
```"""


def point_key(label: str, i: int) -> str:
    return f"{label}.{i + 1}"


def build_prompt(q: dict, scheme_line: dict, answer: dict) -> str:
    label = scheme_line["label"]
    qline = next(l for l in q["lines"] if l["label"] == label)
    out = []
    if q.get("stem"):
        out.append(f"QUESTION INTRO:\n{q['stem']}")

    order = [l["label"] for l in q["lines"]]
    for l in q["lines"]:
        if order.index(l["label"]) >= order.index(label):
            break
        if l["label"] in answer["lines"]:
            out.append(f"EARLIER PART {l['label']} (context only): {l['text']}\n"
                       f"STUDENT: {answer['lines'][l['label']]}")

    unit = qline.get("answerLineUnit")
    unit_note = (f"Answer-line unit printed: {unit} (a missing unit costs nothing)"
                 if unit else "No unit printed on the answer line")
    scheme = "\n".join(
        f"{point_key(label, i)} [{p.get('code', '')}, {p.get('type', '')}] "
        f"({p['marks']} mark{'s' if p['marks'] > 1 else ''}) {p['text']}"
        for i, p in enumerate(scheme_line["points"])
    )
    out.append(
        f"PART TO MARK: {label} ({qline['marks']} marks): {qline['text']}\n{unit_note}\n\n"
        f"MARK SCHEME:\n{scheme}\n\n"
        f"STUDENT ANSWER TO PART {label}:\n{answer['lines'][label]}"
    )
    return "\n\n".join(out)


# ---------------------------------------------------------------- parsing

THINK = re.compile(r"<think>.*?</think>", re.S | re.I)


def parse_reply(reply: str, label: str, points: list[dict]) -> tuple[list[int], list[str]] | None:
    """Return (marks, whys) for the line, or None when the reply can't be read."""
    text = THINK.sub("", reply)
    n = len(points)
    expected_keys = [point_key(label, i) for i in range(n)]

    for m in reversed(list(re.finditer(r"\{", text))):
        chunk = text[m.start():]
        try:
            obj, _ = json.JSONDecoder().raw_decode(chunk)
        except ValueError:
            continue
        if isinstance(obj, dict) and isinstance(obj.get("points"), list) and len(obj["points"]) == n:
            items = obj["points"]
            by_key = {str(g.get("point", "")).strip(): g for g in items if isinstance(g, dict)}
            if all(k in by_key for k in expected_keys):
                ordered = [by_key[k] for k in expected_keys]
            else:
                ordered = items

            marks, whys = [], []
            for p, got in zip(points, ordered):
                try:
                    v = int(got.get("mark"))
                except (TypeError, ValueError, AttributeError):
                    break
                if not 0 <= v <= p["marks"]:
                    break
                marks.append(v)
                whys.append(str(got.get("why", "")))
            if len(marks) == n:
                return marks, whys

    marks = []
    for i, p in enumerate(points):
        hits = re.findall(rf"{re.escape(point_key(label, i))}\"?\s*[:=)]\s*\"?(\d+)", text)
        if not hits or int(hits[-1]) > p["marks"]:
            return None
        marks.append(int(hits[-1]))
    return marks, [""] * n


def apply_c_compensation(qline: dict, points: list[dict], marks: list[int], whys: list[str]) -> tuple[list[int], list[str]]:
    """Apply Cambridge C-mark compensation: if not a 'show that' part and all final_answer
    points are earned in full, every C mark in the part is awarded automatically."""
    if "show that" in qline.get("text", "").lower():
        return marks, whys
    final_indices = [i for i, p in enumerate(points) if p.get("type") == "final_answer"]
    if not final_indices:
        return marks, whys
    if all(marks[i] == points[i]["marks"] for i in final_indices):
        marks = list(marks)
        whys = list(whys)
        for i, p in enumerate(points):
            if str(p.get("code", "")).startswith("C") and marks[i] < p["marks"]:
                marks[i] = p["marks"]
                whys[i] = f"C-mark compensation (final answer correct): {whys[i]}".strip()
    return marks, whys


# ---------------------------------------------------------------- clients

class Api:
    def __init__(self, base: str, key: str):
        self.base = base.rstrip("/")
        self.key = key
        self._local = threading.local()

    def _session(self) -> requests.Session:
        if not hasattr(self._local, "s"):
            s = requests.Session()
            s.headers["Authorization"] = f"Bearer {self.key}"
            self._local.s = s
        return self._local.s

    def call(self, method: str, path: str, **kw):
        last_err = None
        for attempt in range(3):
            try:
                r = self._session().request(method, self.base + path, timeout=60, **kw)
                data = r.json() if r.content else {}
                if not r.ok:
                    details = "\n  ".join(data.get("details", []) or [])
                    raise RuntimeError(f"{method} {path} -> {r.status_code}: {data.get('error')}\n  {details}")
                return data
            except requests.RequestException as e:
                last_err = e
                if hasattr(self._local, "s"):
                    self._local.s.close()
                    del self._local.s
                time.sleep(0.5 * (attempt + 1))
        raise RuntimeError(f"{method} {path} -> connection error after retries: {last_err}")


def ask_model(url: str, key: str, model: str, prompt: str, temperature: float, max_tokens: int) -> str:
    payload = {
        "model": model,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "messages": [{"role": "system", "content": RULES}, {"role": "user", "content": prompt}],
    }
    if config.EXTRA_LLM_PARAMS:
        payload.update(config.EXTRA_LLM_PARAMS)
    last_err = None
    for attempt in range(3):
        try:
            r = requests.post(
                f"{url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json=payload,
                timeout=600,
            )
            r.raise_for_status()
            msg = r.json()["choices"][0]["message"]
            return msg.get("content") or msg.get("reasoning_content") or ""
        except requests.RequestException as e:
            last_err = e
            time.sleep(1.0 * (attempt + 1))
    raise last_err


def git_info() -> tuple[str, bool]:
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True).strip())
        return commit, dirty
    except Exception:
        return "none", True


# ---------------------------------------------------------------- marking

def mark_line(args, q, scheme_line, answer):
    label, points = scheme_line["label"], scheme_line["points"]
    qline = next(l for l in q["lines"] if l["label"] == label)
    prompt = build_prompt(q, scheme_line, answer)
    samples, raws = [], []
    for _ in range(args.samples):
        try:
            raw = ask_model(args.llm_url, args.llm_key, args.model, prompt, args.temperature, args.max_tokens)
        except requests.RequestException as e:
            raw = f"MODEL ERROR: {e}"
        raws.append(raw)
        parsed = parse_reply(raw, label, points)
        if parsed:
            samples.append(parsed)
        if len(samples) > args.samples // 2 and all(s[0] == samples[0][0] for s in samples):
            break
    if not samples:
        return label, None, prompt, raws, ""
    marks = [statistics.median_low(s[0][i] for s in samples) for i in range(len(points))]
    best = next((s for s in samples if s[0] == marks), samples[0])
    marks, whys = apply_c_compensation(qline, points, marks, best[1])
    why = "; ".join(f"{point_key(label, i)}={m} {w}".strip() for i, (m, w) in enumerate(zip(marks, whys)))
    total = min(sum(marks), scheme_line["marks"])
    return label, {"marks": marks, "total": total}, prompt, raws, why


def mark_answer(args, q, scheme, answer):
    lines_to_mark = [l for l in scheme if l["label"] in answer["lines"]]
    lines, prompts, raws, whys, failed = {}, [], [], [], False
    for sl in lines_to_mark:
        label, got, prompt, raw, why = mark_line(args, q, sl, answer)
        prompts.append(prompt)
        raws.append(f"--- {label} ---\n" + "\n=== next sample ===\n".join(raw))
        if got is None:
            failed = True
        else:
            lines[label] = got
            whys.append(why)
    result = {"answerId": answer["id"], "repeat": args.repeat,
              "prompt": "\n\n#####\n\n".join(prompts)[:100000],
              "rawOutput": "\n\n".join(raws)[:100000],
              "reason": " | ".join(whys)[:4000]}
    if failed or not lines:
        result["parseFailed"] = True
    else:
        result["lines"] = lines
    return result


def main():
    t0 = time.time()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--question", help="only answers to this question id")
    ap.add_argument("--limit", type=int, help="only the first N answers (for quick tests)")
    ap.add_argument("--samples", type=int, default=1, help="model calls per line, majority vote (default 1)")
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--max-tokens", type=int, default=config.DEFAULT_MAX_TOKENS)
    ap.add_argument("--workers", type=int, default=config.DEFAULT_WORKERS, help="answers marked in parallel")
    ap.add_argument("--model", default=config.MODEL, help=f"LLM model id (default {config.MODEL})")
    ap.add_argument("--repeat", type=int, default=1, help="repeat number sent with results")
    ap.add_argument("--notes", default="")
    ap.add_argument("--no-close", action="store_true", help="leave the run open")
    ap.add_argument("--dry-run", action="store_true", help="mark and print, but start no run and submit nothing")
    args = ap.parse_args()

    args.llm_url, args.llm_key = config.LLM_URL, config.LLM_KEY
    api = Api(config.MARKING_SERVER, config.MARKING_KEY)

    run_id = None
    if not args.dry_run:
        commit, dirty = git_info()
        run = api.call("POST", "/runs", json={
            "harnessName": "harnesses/per-line-vote-v12-general-100", "gitCommit": commit, "dirty": dirty,
            "model": args.model, "usedMarkingScheme": True,
            "modelSettings": {"temperature": args.temperature, "samples": args.samples, "max_tokens": args.max_tokens},
            "promptTemplate": RULES + "\n\n<per line: intro, earlier parts, part text, unit note, scheme, student answer>",
            "notes": args.notes,
        })
        run_id = run["runId"]
        print(f"run {run_id} on dataset v{run['datasetVersion']} (model={args.model})", flush=True)

    ctx = {"runId": run_id} if run_id else {}
    answers, page = [], 1
    while True:
        params = {**ctx, "page": page, "pageSize": 100}
        if args.question:
            params["questionId"] = args.question
        data = api.call("GET", "/answers", params=params)
        answers += data["answers"]
        if len(answers) >= data["total"] or not data["answers"]:
            break
        page += 1
    if args.limit:
        answers = answers[:args.limit]

    questions, schemes = {}, {}
    for qid in sorted({a["questionId"] for a in answers}):
        questions[qid] = api.call("GET", f"/questions/{qid}", params=ctx)["question"]
        schemes[qid] = api.call("GET", f"/questions/{qid}/scheme", params=ctx)["scheme"]["lines"]
    print(f"{len(answers)} answers, {len(questions)} questions, {args.samples} sample(s) per line", flush=True)

    def work(a):
        res = mark_answer(args, questions[a["questionId"]], schemes[a["questionId"]], a)
        if args.dry_run:
            return a["id"], res, None
        try:
            api.call("POST", f"/runs/{run_id}/results", json=res)
            return a["id"], res, None
        except Exception as e:
            return a["id"], res, str(e)

    errors = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for aid, res, err in pool.map(work, answers):
            got = "PARSE FAILED" if res.get("parseFailed") else {k: v["marks"] for k, v in res["lines"].items()}
            print(f"{aid}: {got}{'  ERROR ' + err if err else ''}", flush=True)
            if args.dry_run and args.limit and args.limit <= 3:
                print(res["prompt"], "\n", res["rawOutput"][-1500:], "\n", flush=True)
            errors += bool(err)

    if args.dry_run:
        return
    if errors:
        print(f"{errors} result(s) were refused; run {run_id} left open", flush=True)
        return
    if not args.no_close:
        api.call("POST", f"/runs/{run_id}/close")
    s = api.call("GET", f"/runs/{run_id}/score")
    elapsed = time.time() - t0
    pct = lambda x: "n/a" if x is None else f"{x * 100:.1f}%"
    o = s["overall"]
    print(f"\nanswers marked {s['answersMarked']}/{s['answersInSplit']} in {elapsed:.1f}s", flush=True)
    print(f"exact total {pct(o['exactTotalAgreement'])}  per line {pct(o['lineAgreement'])}  "
          f"per point {pct(o['pointAgreement'])}  mae {o.get('meanAbsError')}  bias {o['bias']}  parse fails {o['parseFailures']}", flush=True)
    print(f"clear cases {pct(s['clearCases']['exactTotalAgreement'])}  grey {pct(s['greyCases']['exactTotalAgreement'])}", flush=True)
    if s.get("byQuestion"):
        print("\nbyQuestion:", flush=True)
        for qid in sorted(s["byQuestion"]):
            qs = s["byQuestion"][qid]
            print(f"  {qid:12s} n={qs.get('results', '?'):2}  exact={pct(qs.get('exactTotalAgreement')):6s}  "
                  f"line={pct(qs.get('lineAgreement')):6s}  point={pct(qs.get('pointAgreement')):6s}  "
                  f"bias={qs.get('bias')}  fails={qs.get('parseFailures')}", flush=True)

    log_dir = ROOT / "run_logs"
    log_dir.mkdir(exist_ok=True)
    (log_dir / f"run-{run_id}-score.json").write_text(
        json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if s.get("detail"):
        (ROOT / f"run-{run_id}-disagreements.json").write_text(
            json.dumps(s["disagreements"], indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"{len(s['disagreements'])} disagreements saved to run-{run_id}-disagreements.json "
              "(read the reasons to improve RULES; don't paste answers into the prompt)", flush=True)


if __name__ == "__main__":
    main()
