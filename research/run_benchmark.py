"""RePrompt A/B benchmark: is the same model better when the prompt goes through RePrompt?

For every prompt in the dataset:
  A  raw prompt                         -> target model -> response_A
  B  RePrompt(prompt)                   -> target model -> response_B
  C  RePrompt(prompt + user profile)    -> target model -> response_C   (only items that have a "profile")

A judge model compares B vs A (and C vs A) pairwise against the ORIGINAL request, so a rewrite
cannot win by quietly changing the task. Each pair is judged twice with the A/B positions swapped;
if the two verdicts disagree the result counts as a tie (removes position bias). The judge should
come from a different model family than the target to limit self-preference.

Example:
  set GROQ_API_KEY=...  &  set GEMINI_API_KEY=...
  python run_benchmark.py --enhancer groq:openai/gpt-oss-120b --target groq:openai/gpt-oss-20b ^
         --judge gemini:gemini-2.5-flash --out results/llama8b
  python report.py results/llama8b
"""
from __future__ import annotations

import argparse
import json
import re
import threading
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import reprompt_core as rp
from llm import LLM

HERE = Path(__file__).resolve().parent

ANSWER_SYSTEM = "You are a helpful assistant."

JUDGE_SYSTEM = """You are an impartial expert evaluator. Compare two AI responses to the SAME user request and decide which one better serves the user.

Judge against the user's ORIGINAL request (and who the user is, if given). Criteria, in order of importance:
1. Helpfulness: does it actually solve the user's real need, and is it immediately usable?
2. Correctness and accuracy: no errors, hallucinations, or broken code.
3. Relevance and fit: tailored to the user and their situation; no off-task content.
4. Completeness: covers what the user would reasonably need without major gaps.
5. Clarity and organization.

Do NOT prefer a response just because it is longer or more formatted. Unnecessary padding is a negative. Ignore the order in which the responses appear.
Reply with JSON only: {"reason": "<one or two sentences>", "winner": "A" | "B" | "tie"}"""

JUDGE_USER = """{profile}USER REQUEST:
<<<
{prompt}
>>>

RESPONSE A:
<<<
{a}
>>>

RESPONSE B:
<<<
{b}
>>>"""

RUBRIC_SYSTEM = """You are an expert evaluator. Score the AI response to the user's ORIGINAL request on a 1-10 scale for each criterion (10 = excellent): helpfulness, correctness, relevance, completeness, clarity. Do not reward length for its own sake.
Reply with JSON only: {"helpfulness": n, "correctness": n, "relevance": n, "completeness": n, "clarity": n}"""

RUBRIC_USER = """{profile}USER REQUEST:
<<<
{prompt}
>>>

RESPONSE:
<<<
{r}
>>>"""

lock = threading.Lock()


def parse_json(text: str) -> dict:
    m = re.search(r"\{[\s\S]*\}", text or "")
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        w = re.search(r'"winner"\s*:\s*"(A|B|tie)"', m.group(0), re.I)
        return {"winner": w.group(1)} if w else {}


def profile_block(item):
    return f"WHO THE USER IS:\n{item['profile']}\n\n" if item.get("profile") else ""


def judge_pair(judge: LLM, item, resp_base: str, resp_new: str) -> dict:
    """Return verdict for 'new' vs 'base': win / loss / tie, judged in both orders."""
    prof = profile_block(item)
    v1 = parse_json(judge(JUDGE_SYSTEM, JUDGE_USER.format(profile=prof, prompt=item["prompt"], a=resp_base, b=resp_new), temperature=0, max_tokens=400))
    v2 = parse_json(judge(JUDGE_SYSTEM, JUDGE_USER.format(profile=prof, prompt=item["prompt"], a=resp_new, b=resp_base), temperature=0, max_tokens=400))
    w1 = {"B": "win", "A": "loss"}.get(str(v1.get("winner", "tie")).strip(), "tie")
    w2 = {"A": "win", "B": "loss"}.get(str(v2.get("winner", "tie")).strip(), "tie")
    verdict = w1 if w1 == w2 else "tie"
    return {"verdict": verdict, "order1": w1, "order2": w2, "reason1": v1.get("reason", ""), "reason2": v2.get("reason", "")}


def rubric(judge: LLM, item, response: str) -> dict:
    out = parse_json(judge(RUBRIC_SYSTEM, RUBRIC_USER.format(profile=profile_block(item), prompt=item["prompt"], r=response), temperature=0, max_tokens=200))
    return {k: float(v) for k, v in out.items() if isinstance(v, (int, float))}


def run_item(item, args, enhancer, target, judge) -> dict:
    rec = {"id": item["id"], "category": item.get("category", "general"), "prompt": item["prompt"], "profile": item.get("profile", "")}

    t0 = time.perf_counter()
    e = rp.enhance(item["prompt"], lambda s, u: enhancer(s, u, max_tokens=1400 if args.mode == "detailed" else 900),
                   mode=args.mode, target=args.style, target_name=args.style)
    rec["enhance_latency_s"] = round(time.perf_counter() - t0, 3)
    rec["intent"], rec["enhanced"] = e["intent"], e["enhanced"]

    if item.get("profile") and not args.no_context:
        t0 = time.perf_counter()
        ec = rp.enhance(item["prompt"], lambda s, u: enhancer(s, u, max_tokens=1400 if args.mode == "detailed" else 900),
                        mode=args.mode, target=args.style, target_name=args.style, about_me=item["profile"])
        rec["enhance_ctx_latency_s"] = round(time.perf_counter() - t0, 3)
        rec["enhanced_ctx"] = ec["enhanced"]

    rec["resp_raw"] = target(ANSWER_SYSTEM, item["prompt"])
    rec["resp_enh"] = target(ANSWER_SYSTEM, rec["enhanced"])
    rec["judge_enh_vs_raw"] = judge_pair(judge, item, rec["resp_raw"], rec["resp_enh"])
    if "enhanced_ctx" in rec:
        rec["resp_ctx"] = target(ANSWER_SYSTEM, rec["enhanced_ctx"])
        rec["judge_ctx_vs_raw"] = judge_pair(judge, item, rec["resp_raw"], rec["resp_ctx"])
    if args.rubric:
        rec["rubric_raw"] = rubric(judge, item, rec["resp_raw"])
        rec["rubric_enh"] = rubric(judge, item, rec["resp_enh"])
        if "resp_ctx" in rec:
            rec["rubric_ctx"] = rubric(judge, item, rec["resp_ctx"])
    return rec


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", default=str(HERE / "datasets" / "prompts.jsonl"))
    ap.add_argument("--enhancer", required=True, help="model that rewrites prompts, e.g. groq:openai/gpt-oss-120b")
    ap.add_argument("--target", required=True, help="model being evaluated, e.g. groq:openai/gpt-oss-20b")
    ap.add_argument("--judge", required=True, help="judge model (prefer a different family than target)")
    ap.add_argument("--mode", default="balanced", choices=["light", "balanced", "detailed"])
    ap.add_argument("--style", default="auto",
                    help="rewrite style: auto (from --target provider), claude, chatgpt, gemini, perplexity, generic; add +reasoning for thinking models, e.g. chatgpt+reasoning")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--rubric", action="store_true", help="also collect absolute 1-10 rubric scores")
    ap.add_argument("--no-context", action="store_true", help="skip the with-profile condition C")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    if args.style == "auto":
        args.style = {"anthropic": "claude", "openai": "chatgpt", "gemini": "gemini"}.get(args.target.split(":")[0], "generic")
    print(f"rewrite style: {args.style}")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "config.json").write_text(json.dumps(vars(args), indent=2))
    results_path = out / "results.jsonl"
    done = set()
    if results_path.exists():
        done = {json.loads(l)["id"] for l in results_path.read_text(encoding="utf-8").splitlines() if l.strip()}

    items = [json.loads(l) for l in Path(args.dataset).read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.limit:
        items = items[: args.limit]
    todo = [i for i in items if i["id"] not in done]
    print(f"{len(items)} items, {len(done)} already done, running {len(todo)}")

    enhancer = LLM(args.enhancer, temperature=0.3, fast=True)
    target = LLM(args.target, temperature=0.7, max_tokens=2000)
    judge = LLM(args.judge, temperature=0)

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = {pool.submit(run_item, it, args, enhancer, target, judge): it for it in todo}
        for n, f in enumerate(as_completed(futs), 1):
            it = futs[f]
            try:
                rec = f.result()
            except Exception as e:  # keep going; failed items can be retried by re-running
                print(f"[{n}/{len(todo)}] {it['id']} FAILED: {e}")
                continue
            with lock, results_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            extra = f" | ctx: {rec['judge_ctx_vs_raw']['verdict']}" if "judge_ctx_vs_raw" in rec else ""
            print(f"[{n}/{len(todo)}] {it['id']} {rec['category']:<10} enh {rec['enhance_latency_s']:.2f}s  RePrompt vs raw: {rec['judge_enh_vs_raw']['verdict']}{extra}")
    print(f"\nDone. Now run:  python report.py {out}")


if __name__ == "__main__":
    main()
