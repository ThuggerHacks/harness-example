"""Marking harness: marks every answer WITH the marking scheme, one call per line,
routing each question part to a concise, category-specific Cambridge IGCSE Physics
(0625) examiner prompt:
- CALC_RULES: calculation parts (C/M/A marks, answer-line units, Calculate/Show that)
- PRACTICAL_RULES: non-calculation experimental-method / apparatus-procedure parts
- EXPLANATION_RULES: non-calculation conceptual / physics-explanation parts

    pip install requests
    copy .env.example .env      (then fill in the keys)
    python harness.py                       # full open split (defaults from config.py)
    python harness.py --question dens-002   # one question only
    python harness.py --dry-run --limit 2   # print prompts and marks, submit nothing
    python harness.py --samples 3 --temperature 0.3

Settings come from config.py (which reads .env / environment variables).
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

import config

HERE = Path(__file__).resolve().parent


# ---------------------------------------------------------------- category-routed prompts

_COMMON_JSON_TAIL = """Work through each point briefly, then end your reply with a JSON block exactly
like this (one entry per marking point, in order):
```json
{"points": [{"point": "b.1", "mark": 1, "why": "states rho = m/V"}, {"point": "b.2", "mark": 0, "why": "..."}]}
```"""

CALC_RULES = f"""You are a senior Cambridge IGCSE Physics (0625) examiner marking ONE calculation
part against the mark scheme, point by point.

How to mark:
1. Judge every marking point on its own: 0 up to its value. Ignore any part cap
   (applied later). Lines labelled "earlier part" or "earlier question context"
   are context only; do not mark them.
2. Equivalents & notation: accept standard symbols, equivalent wording, and any
   correct rearrangement of an equation. Inside a point, "OR" / "/" means either
   suffices; "AND" means all joined elements must be present. When a scheme point
   writes "× 10ⁿ" (power-of-ten placeholder), correct significant figures with a
   power-of-ten slip still earn that method point.
3. Code letters in the scheme:
   - C (compensation) marks:
     * If the final answer is numerically correct (and this is NOT a "show that"
       part), award EVERY C mark automatically (= 1), even if working/formula
       is missing or contains an error.
     * When the final answer is wrong or missing (or in a "show that" part),
       judge each C point individually with positive marking: a correct step
       earns its mark even if a later step fails. A correct C-mark numerical
       substitution ALSO implies the formula was used and earns the preceding
       C-mark formula point (unless an explicitly wrong/inverted formula was
       written).
   - "Show that..." parts: the target value is given in the question; merely
     repeating the given target earns 0. The student must show the working/
     substitution (and the unrounded/more-exact value where expected); C/M marks
     are NOT awarded automatically from the final number alone.
   - M (method) marks: must be shown in the working (not awarded from answer alone).
   - A (accuracy) marks: the final value must agree with the scheme.
     * An unrounded value or extra significant figures that round to the scheme
       value at the scheme's precision (e.g. 4.64 rounding to 4.6 at 2 s.f.)
       is CORRECT.
     * Brackets in the scheme, e.g. "2.4(0)" or "(g/cm3)", mean optional text.
     * An A mark normally needs its M mark (if an M mark exists), unless the
       scheme notes all marks for a correct answer.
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
     instead of kJ), credit it as correct even if another unit is printed.
5. Wrong physics, hedges, & ECF:
   - When the final answer is wrong or missing, wrong physics or an inverted
     formula earns 0 for THAT specific step/point.
   - Hedges ("X or Y", "either X or Y"): if the student gives two different
     final answers and one is wrong, the examiner does NOT pick the right one —
     award 0 for the final-answer point (uncontradicted working points still
     stand).
   - Error carried forward: a wrong value from an EARLIER part, used correctly
     here, still earns this part's method marks.

{_COMMON_JSON_TAIL}"""

PRACTICAL_RULES = f"""You are a senior Cambridge IGCSE Physics (0625) examiner marking ONE practical /
experimental-method part against the mark scheme, point by point.

How to mark:
1. Judge every marking point on its own: 0 up to its value. Judge every point
   even when the part's maximum is reached (the cap is applied later). Lines
   labelled "earlier part" or "earlier question context" are context only; do
   not mark them.
2. Equivalents, "AND"/"OR", and alternative valid experimental methods:
   - Accept equivalent wording ("owtte" = or words to that effect). Spelling
     does not matter when meaning is clear.
   - Inside a scheme point, "OR" / "/" means either suffices; "AND" means ALL
     joined elements must be present. Note that "[alternative: ...]" in the
     scheme marks an equally valid alternative method path (e.g. displacement/
     overflow can instead of direct cylinder readings).
   - Alternative valid practical methods: if the student describes a complete,
     scientifically valid alternative method using the given apparatus (e.g.
     collecting and measuring displaced overflow fluid rather than subtracting
     initial and final cylinder levels), credit EVERY corresponding scheme point
     whose functional role is achieved: credit the setup point when the water
     and measuring cylinder are properly prepared for displacement (it does NOT
     need to be partially filled first if an overflow vessel is filled and the
     cylinder is used to measure the displaced water), credit execution/immersion,
     credit reading the collected water as the reading step, and credit obtaining
     the target quantity directly without needing subtraction.
3. Concrete experimenter actions & apparatus required:
   - Every procedural point must describe a deliberate action performed by the
     experimenter with the specified apparatus. Do NOT infer unstated apparatus
     (e.g. do not assume a measuring cylinder when the student only writes
     generic "the water").
   - Merely stating a physical consequence or fact (e.g. saying an object
     displaces liquid without describing the experimenter placing/submerging it),
     a tautology, or a generic measurement tip (like eye-level reading) without
     the concrete step earns 0.
   - Do NOT double-count a single vague observation of a rise for two separate
     steps: observing how much the water rises/goes up DOES satisfy a point
     asking for the "increase in volume" (when the object was put in the water),
     but does NOT satisfy a "reading/new volume noted" point — noting a reading
     requires explicitly stating that a measurement or reading is taken or
     recorded.
4. Hedges & keyword lists:
   - A comma-separated keyword list without concrete procedural clauses earns 0
     (unless a scheme point literally says "mentioned").
   - If the student hedges ("X or Y") with a wrong option, award 0 for the
     hedged point.

{_COMMON_JSON_TAIL}"""

EXPLANATION_RULES = f"""You are a senior Cambridge IGCSE Physics (0625) examiner marking ONE conceptual
explanation part against the mark scheme, point by point.

How to mark:
1. Judge every marking point (B mark) independently on its own: 0 up to its
   value, even when the part's maximum is reached (cap applied later). Lines
   labelled "earlier part" or "earlier question context" are context only; do
   not mark them.
2. Equivalents, "AND"/"OR", ECF, and independent B points:
   - Accept equivalent physics wording ("ora" = or reverse argument). Inside a
     point, "OR" / "/" means either suffices; "AND" means ALL joined elements
     must be present.
   - Error carried forward (ECF): if an earlier calculation part produced a
     wrong value and this explanation draws a physically consistent conclusion
     from that earlier value, credit ECF where valid.
   - Because B marks are independent, award each B point when its own required
     claim is true and uncontradicted — do NOT withhold an independent B point
     merely because an earlier B point in the sentence (e.g. before "so") was
     wrong.
3. Hedges & keyword-list stuffing:
   - Hedges ("X or Y", "X or maybe Y"): if one alternative is wrong physics,
     award 0 for every point whose claim/mechanism is hedged — NEVER pick the
     right half of a hedge. However, do NOT forfeit:
     (a) a separate independent B point whose own claim is clear and unhedged, or
     (b) a pure "mentioned" point (where the scheme says "mentioned") unless the
         student denies that thing exists.
   - Keyword-list rule: ANY comma-separated list of nouns, terms, or
     adjective+noun labels (without a full sentence/clause saying what does
     what) is keyword stuffing and earns 0 for every process/action point.
     ONLY award a point for a list item when the scheme literally says "mentioned".
4. Strict subject & property matching vs motion-only positive marking:
   - Microscopic vs macroscopic: when a scheme point specifies particles, atoms,
     molecules, or ions (outside parentheses), ALWAYS check that the student
     explicitly attributes the action/energy gain to those particles. A purely
     macroscopic statement about a bulk substance heating up or getting hot
     earns 0 (even if particles appear in another clause). Likewise, do NOT
     infer energy gain from heat merely passing/vibrating from particle to
     particle — energy gain or faster particle motion must be explicitly stated.
   - Subject & property precision: when a scheme point specifies a subject or
     property/cause, every specified element must be right. Award 0 if the student:
     * substitutes a wrong subject ("heat", or vague adjective labels like "the
       hot"/"the cold") instead of explicitly stating that the fluid/substance
       itself moves or circulates — do NOT treat "the hot"/"the cold" or a
       phenomenon buzzword (such as naming a current) as shorthand for the fluid
       circulating unless the fluid/liquid itself is explicitly stated as what
       moves/circulates;
     * relies on a particle misconception (particles changing size or mass/weight);
     * omits lower density, hedges/contradicts the density change, or links rising
       to a wrong reason when the scheme point itself specifies "less dense"
       (a point requiring "less dense [fluid] rises" is forfeited if the density
       claim is hedged or contradicted, because lower density is part of that
       point's own claim);
     * applies a radiative verb (reflect/absorb/emit) to a non-physical entity
       such as "cold" rather than thermal energy/radiation (wrong property, NOT
       motion-only).
   - Positive marking on slash-OR / motion-only points: remember `/` means OR.
     Whenever an accepted alternative in a scheme point ONLY requires that a
     named entity travels/moves through a medium (without specifying why it
     moves, what it carries, or the direction of energy flow), you MUST AWARD
     the mark whenever the student explicitly states that the named entity
     actually travels/moves across that medium — EVEN IF attributed to a wrong
     driving mechanism or reversed energy-flow direction — provided it is not
     hedged. Note: vibrating in place and passing vibrations along a chain is
     NOT travelling/moving through the medium (earns 0).

{_COMMON_JSON_TAIL}"""

_PRACTICAL_SIGNALS = (
    "describe an experiment",
    "describe a method",
    "describe how to measure",
    "describe how to determine",
    "describe how the student can",
    "describe how she can",
    "describe how he can",
    "describe how you would",
)


def is_calculation_part(qline: dict, scheme_line: dict) -> bool:
    """Return True for calculation/quantitative parts; False for non-calculation parts."""
    points = scheme_line.get("points", [])
    if any(
        str(p.get("code", "")).startswith(("C", "M", "A"))
        or p.get("type") in ("method", "final_answer")
        for p in points
    ):
        return True
    if qline.get("answerLineUnit"):
        return True
    qtext = qline.get("text", "").lower()
    if ("calculate " in qtext or "show that " in qtext) and not any(
        sig in qtext for sig in _PRACTICAL_SIGNALS
    ):
        return True
    return False


def classify_part(qline: dict, scheme_line: dict) -> str:
    """Return 'CALC', 'PRACTICAL', or 'EXPLANATION' using general metadata only."""
    if is_calculation_part(qline, scheme_line):
        return "CALC"
    qtext = qline.get("text", "").lower()
    if any(sig in qtext for sig in _PRACTICAL_SIGNALS):
        return "PRACTICAL"
    return "EXPLANATION"


def select_system_prompt(qline: dict, scheme_line: dict) -> str:
    cat = classify_part(qline, scheme_line)
    if cat == "CALC":
        return CALC_RULES
    if cat == "PRACTICAL":
        return PRACTICAL_RULES
    return EXPLANATION_RULES


def point_key(label: str, i: int) -> str:
    return f"{label}.{i + 1}"


def build_prompt(q: dict, scheme_line: dict, answer: dict) -> str:
    label = scheme_line["label"]
    qline = next(l for l in q["lines"] if l["label"] == label)
    out = []
    if q.get("stem"):
        out.append(f"QUESTION INTRO:\n{q['stem']}")

    # Earlier parts as context: include both student answers (for ECF) and unmarked
    # earlier parts (which may introduce values/conditions needed by later parts).
    order = [l["label"] for l in q["lines"]]
    for l in q["lines"]:
        if order.index(l["label"]) >= order.index(label):
            break
        if l["label"] in answer["lines"]:
            out.append(f"EARLIER PART {l['label']} (context only): {l['text']}\n"
                       f"STUDENT: {answer['lines'][l['label']]}")
        elif l.get("text"):
            out.append(f"EARLIER QUESTION CONTEXT {l['label']} (unmarked, do not mark): {l['text']}")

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

    # 1. Last JSON object with a "points" list.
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

    # 2. Fallback: last "b.1: 1" style line for each point.
    marks = []
    for i, p in enumerate(points):
        hits = re.findall(rf"{re.escape(point_key(label, i))}\"?\s*[:=)]\s*\"?(\d+)", text)
        if not hits or int(hits[-1]) > p["marks"]:
            return None
        marks.append(int(hits[-1]))
    return marks, [""] * n


def apply_scheme_postrules(qline: dict, points: list[dict], marks: list[int], whys: list[str]) -> tuple[list[int], list[str]]:
    """Apply deterministic Cambridge scheme post-rules:
    1. Enforce explicit '(only if M1 earned)' dependencies.
    2. Enforce C-mark compensation: if not a 'show that' part and all final_answer
       points are earned in full, every C mark in the part is awarded automatically.
    """
    marks = list(marks)
    whys = list(whys)

    m1_indices = [i for i, p in enumerate(points) if str(p.get("code", "")).upper() == "M1"]
    if m1_indices and any(marks[i] == 0 for i in m1_indices):
        for i, p in enumerate(points):
            if "only if m1 earned" in str(p.get("text", "")).lower() and marks[i] > 0:
                marks[i] = 0
                whys[i] = f"Withheld (only if M1 earned): {whys[i]}".strip()

    if "show that" in qline.get("text", "").lower():
        return marks, whys
    final_indices = [i for i, p in enumerate(points) if p.get("type") == "final_answer"]
    if final_indices and all(marks[i] == points[i]["marks"] for i in final_indices):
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
        for attempt in range(max(1, config.API_RETRIES)):
            try:
                r = self._session().request(method, self.base + path, timeout=config.API_TIMEOUT, **kw)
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


def ask_model(url: str, key: str, model: str, system_prompt: str, prompt: str,
              temperature: float, max_tokens: int) -> str:
    payload = {
        "model": model,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": prompt}],
    }
    if config.EXTRA_LLM_PARAMS:
        payload.update(config.EXTRA_LLM_PARAMS)
    last_err = None
    for attempt in range(max(1, config.LLM_RETRIES)):
        try:
            r = requests.post(
                f"{url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json=payload,
                timeout=config.LLM_TIMEOUT,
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
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=HERE, text=True).strip()
        dirty = bool(subprocess.check_output(["git", "status", "--porcelain"], cwd=HERE, text=True).strip())
        return commit, dirty
    except Exception:
        return "none", True


# ---------------------------------------------------------------- marking

def mark_line(args, q, scheme_line, answer):
    label, points = scheme_line["label"], scheme_line["points"]
    qline = next(l for l in q["lines"] if l["label"] == label)
    system_prompt = select_system_prompt(qline, scheme_line)
    prompt = build_prompt(q, scheme_line, answer)
    samples, raws = [], []
    for _ in range(args.samples):
        try:
            raw = ask_model(args.llm_url, args.llm_key, args.model, system_prompt, prompt,
                            args.temperature, args.max_tokens)
        except requests.RequestException as e:
            raw = f"MODEL ERROR: {e}"
        raws.append(raw)
        parsed = parse_reply(raw, label, points)
        if parsed:
            samples.append(parsed)
        # Stop early once a majority agrees on every point: more samples can't change the vote.
        if len(samples) > args.samples // 2 and all(s[0] == samples[0][0] for s in samples):
            break
    if not samples:
        return label, None, prompt, raws, ""
    # Majority vote per point (median_low = majority for 0/1, sensible for 2-mark points).
    marks = [statistics.median_low(s[0][i] for s in samples) for i in range(len(points))]
    best = next((s for s in samples if s[0] == marks), samples[0])
    marks, whys = apply_scheme_postrules(qline, points, marks, best[1])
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
    result = {"repeat": args.repeat,
              "prompt": "\n\n#####\n\n".join(prompts)[:100000],
              "rawOutput": "\n\n".join(raws)[:100000],
              "reason": " | ".join(whys)[:4000]}
    if answer.get("id"):
        result["answerId"] = answer["id"]
    else:
        result["customAnswer"] = {"questionId": answer["questionId"], "lines": answer["lines"]}
    if getattr(args, "dataset_version", None) is not None:
        result["datasetVersion"] = args.dataset_version
    if failed or not lines:
        result["parseFailed"] = True
    else:
        result["lines"] = lines
    return result


def main():
    t0 = time.time()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles default to cp1252
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--harness-name", default=config.HARNESS_NAME,
                    help=f"harness name logged on server (default {config.HARNESS_NAME})")
    ap.add_argument("--dataset-version", type=int, default=config.DATASET_VERSION,
                    help="dataset version to pin (default: latest / config.DATASET_VERSION)")
    ap.add_argument("--split", choices=["open", "hidden"], default=config.SPLIT,
                    help=f"dataset split (default {config.SPLIT})")
    ap.add_argument("--question", default=config.QUESTION_ID, help="only answers to this question id")
    ap.add_argument("--answer", default=config.ANSWER_ID, help="only mark this single answer id")
    ap.add_argument("--tag", default=config.TAG, help="only answers with this tag")
    ap.add_argument("--source", choices=["synthetic", "real"], default=config.SOURCE,
                    help="only answers from this source")
    ap.add_argument("--limit", type=int, default=config.LIMIT, help="only the first N answers (for quick tests)")
    ap.add_argument("--page-size", type=int, default=config.PAGE_SIZE,
                    help=f"answers fetched per page, max 500 (default {config.PAGE_SIZE})")
    ap.add_argument("--samples", type=int, default=config.DEFAULT_SAMPLES,
                    help=f"model calls per line, majority vote (default {config.DEFAULT_SAMPLES})")
    ap.add_argument("--temperature", type=float, default=config.DEFAULT_TEMPERATURE)
    ap.add_argument("--max-tokens", type=int, default=config.DEFAULT_MAX_TOKENS)
    ap.add_argument("--workers", type=int, default=config.DEFAULT_WORKERS, help="answers marked in parallel")
    ap.add_argument("--model", default=config.MODEL, help=f"LLM model id (default {config.MODEL})")
    ap.add_argument("--repeat", type=int, default=config.DEFAULT_REPEAT,
                    help=f"repeat number sent with results (default {config.DEFAULT_REPEAT})")
    ap.add_argument("--notes", default=config.NOTES)
    ap.add_argument("--close", action=argparse.BooleanOptionalAction, default=not config.NO_CLOSE,
                    help="close the run after submitting results (--no-close leaves it open)")
    ap.add_argument("--dry-run", action=argparse.BooleanOptionalAction, default=config.DRY_RUN,
                    help="mark and print, but start no run and submit nothing")
    args = ap.parse_args()

    args.llm_url, args.llm_key = config.LLM_URL, config.LLM_KEY
    api = Api(config.MARKING_SERVER, config.MARKING_KEY)

    run_id = None
    if not args.dry_run:
        commit, dirty = git_info()
        prompt_summary = (
            "=== ROUTED CALC_RULES ===\n" + CALC_RULES
            + "\n\n=== ROUTED PRACTICAL_RULES ===\n" + PRACTICAL_RULES
            + "\n\n=== ROUTED EXPLANATION_RULES ===\n" + EXPLANATION_RULES
            + "\n\n<per line: intro, earlier parts/context, part text, unit note, scheme, student answer>"
        )
        run_payload = {
            "harnessName": args.harness_name,
            "gitCommit": commit,
            "dirty": dirty,
            "model": args.model,
            "usedMarkingScheme": config.USED_MARKING_SCHEME,
            "split": args.split,
            "modelSettings": {
                "temperature": args.temperature,
                "samples": args.samples,
                "max_tokens": args.max_tokens,
                **config.EXTRA_LLM_PARAMS,
            },
            "promptTemplate": prompt_summary,
            "notes": args.notes,
        }
        if args.dataset_version is not None:
            run_payload["datasetVersion"] = args.dataset_version
        if config.RUN_EXTRA:
            run_payload["extra"] = config.RUN_EXTRA
        run = api.call("POST", "/runs", json=run_payload)
        run_id = run["runId"]
        print(
            f"run {run_id} on dataset v{run['datasetVersion']} "
            f"(split={args.split}, harness={args.harness_name}, model={args.model})",
            flush=True,
        )

    if run_id:
        ctx = {"runId": run_id}
    elif args.dataset_version is not None:
        ctx = {"version": args.dataset_version}
    else:
        ctx = {}

    if args.answer:
        answers = [api.call("GET", f"/answers/{args.answer}", params=ctx)["answer"]]
    else:
        answers, page = [], 1
        page_size = min(max(1, args.page_size), 500)
        while True:
            params = {**ctx, "page": page, "pageSize": page_size}
            if args.question:
                params["questionId"] = args.question
            if args.tag:
                params["tag"] = args.tag
            if args.source:
                params["source"] = args.source
            data = api.call("GET", "/answers", params=params)
            answers += data["answers"]
            if len(answers) >= data["total"] or not data["answers"]:
                break
            page += 1
    for custom in config.CUSTOM_ANSWERS:
        answers.append({"id": None, "questionId": custom["questionId"], "lines": custom["lines"]})
    if args.limit:
        answers = answers[:args.limit]

    questions, schemes = {}, {}
    for qid in sorted({a["questionId"] for a in answers}):
        questions[qid] = api.call("GET", f"/questions/{qid}", params=ctx)["question"]
        schemes[qid] = api.call("GET", f"/questions/{qid}/scheme", params=ctx)["scheme"]["lines"]
    print(f"{len(answers)} answers, {len(questions)} questions, {args.samples} sample(s) per line", flush=True)

    def work(a):
        res = mark_answer(args, questions[a["questionId"]], schemes[a["questionId"]], a)
        label_id = a.get("id") or f"custom:{a['questionId']}"
        if args.dry_run:
            return label_id, res, None
        try:
            api.call("POST", f"/runs/{run_id}/results", json=res)
            return label_id, res, None
        except Exception as e:
            return label_id, res, str(e)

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
    if args.close:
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

    log_dir = HERE / "run_logs"
    log_dir.mkdir(exist_ok=True)
    (log_dir / f"run-{run_id}-score.json").write_text(
        json.dumps(s, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if s.get("detail"):
        Path(HERE / f"run-{run_id}-disagreements.json").write_text(
            json.dumps(s["disagreements"], indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"{len(s['disagreements'])} disagreements saved to run-{run_id}-disagreements.json "
              "(read the reasons to improve RULES; don't paste answers into the prompt)", flush=True)


if __name__ == "__main__":
    main()
