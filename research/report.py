"""Summarize a benchmark run: win rates with bootstrap CIs, sign test, per-category, rubric, latency.

Usage: python report.py results/<run>   -> writes results/<run>/report.md and human_eval.csv
"""
from __future__ import annotations

import csv
import json
import math
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path


def win_rate(verdicts):
    if not verdicts:
        return float("nan")
    return sum(1 if v == "win" else 0.5 if v == "tie" else 0 for v in verdicts) / len(verdicts)


def bootstrap_ci(verdicts, n=5000, seed=0):
    if not verdicts:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    stats = sorted(win_rate([rng.choice(verdicts) for _ in verdicts]) for _ in range(n))
    return stats[int(0.025 * n)], stats[int(0.975 * n)]


def sign_test_p(wins, losses):
    """Two-sided exact binomial sign test, ties excluded."""
    n = wins + losses
    if n == 0:
        return 1.0
    k = max(wins, losses)
    p = sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n
    return min(1.0, 2 * p)


def pct(x):
    return "n/a" if x != x else f"{100 * x:.1f}%"


def summarize(name, verdicts):
    w, t, l = verdicts.count("win"), verdicts.count("tie"), verdicts.count("loss")
    lo, hi = bootstrap_ci(verdicts)
    return f"| {name} | {len(verdicts)} | {w} / {t} / {l} | **{pct(win_rate(verdicts))}** | {pct(lo)} – {pct(hi)} | {sign_test_p(w, l):.4f} |"


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main(run_dir):
    run = Path(run_dir)
    cfg = json.loads((run / "config.json").read_text())
    recs = [json.loads(l) for l in (run / "results.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    recs.sort(key=lambda r: r["id"])

    enh = [r["judge_enh_vs_raw"]["verdict"] for r in recs]
    ctx_recs = [r for r in recs if "judge_ctx_vs_raw" in r]
    ctx = [r["judge_ctx_vs_raw"]["verdict"] for r in ctx_recs]
    enh_on_ctx_items = [r["judge_enh_vs_raw"]["verdict"] for r in ctx_recs]
    consistency = sum(r["judge_enh_vs_raw"]["order1"] == r["judge_enh_vs_raw"]["order2"] for r in recs) / max(1, len(recs))

    lines = [
        "# RePrompt benchmark report",
        "",
        f"- **Target model (same model in every condition):** `{cfg['target']}`",
        f"- **Enhancer:** `{cfg['enhancer']}` · mode `{cfg['mode']}` · style `{cfg['style']}`",
        f"- **Judge:** `{cfg['judge']}`, pairwise, both orders (disagreement counts as a tie)",
        f"- **Prompts:** {len(recs)} · judge order-consistency {pct(consistency)}",
        "",
        "## Headline: is the same model better with RePrompt?",
        "",
        "Win rate = (wins + ½ ties) / n for the RePrompt response vs the raw-prompt response. 50% means no difference.",
        "",
        "| Comparison | n | Win / Tie / Loss | Win rate | 95% CI (bootstrap) | Sign-test p |",
        "|---|---|---|---|---|---|",
        summarize("RePrompt vs raw prompt", enh),
    ]
    if ctx:
        lines += [
            summarize("RePrompt + user context vs raw (profile items)", ctx),
            summarize("RePrompt without context vs raw (same profile items)", enh_on_ctx_items),
        ]

    lines += ["", "## By category (RePrompt vs raw)", "", "| Category | n | W / T / L | Win rate |", "|---|---|---|---|"]
    by_cat = defaultdict(list)
    for r in recs:
        by_cat[r["category"]].append(r["judge_enh_vs_raw"]["verdict"])
    for c, vs in sorted(by_cat.items()):
        lines.append(f"| {c} | {len(vs)} | {vs.count('win')} / {vs.count('tie')} / {vs.count('loss')} | {pct(win_rate(vs))} |")

    if any("rubric_raw" in r for r in recs):
        dims = ["helpfulness", "correctness", "relevance", "completeness", "clarity"]
        lines += ["", "## Absolute rubric scores (1–10, mean)", "", "| Criterion | Raw | RePrompt | Δ |" + (" RePrompt+ctx (profile items) |" if ctx else ""),
                  "|---|---|---|---|" + ("---|" if ctx else "")]
        for d in dims + ["mean"]:
            def mean(key, rs):
                vals = []
                for r in rs:
                    sc = r.get(key) or {}
                    v = statistics.mean([sc[x] for x in dims if x in sc]) if d == "mean" and sc else sc.get(d)
                    if v is not None:
                        vals.append(v)
                return statistics.mean(vals) if vals else float("nan")
            a, b = mean("rubric_raw", recs), mean("rubric_enh", recs)
            row = f"| {d} | {a:.2f} | {b:.2f} | {b - a:+.2f} |"
            if ctx:
                row += f" {mean('rubric_ctx', ctx_recs):.2f} |"
            lines.append(row)

    lat = sorted(r["enhance_latency_s"] for r in recs)
    p = lambda q: lat[min(len(lat) - 1, int(q * len(lat)))]
    lines += [
        "",
        "## Speed and size",
        "",
        f"- Enhancement latency: median **{statistics.median(lat):.2f}s**, p90 {p(0.9):.2f}s, max {lat[-1]:.2f}s",
        f"- Prompt length (words): raw {statistics.mean(len(r['prompt'].split()) for r in recs):.0f} → enhanced {statistics.mean(len(r['enhanced'].split()) for r in recs):.0f}",
        f"- Response length (words): raw {statistics.mean(len(r['resp_raw'].split()) for r in recs):.0f} vs RePrompt {statistics.mean(len(r['resp_enh'].split()) for r in recs):.0f}  (check for length bias)",
        "",
        "## Examples",
    ]
    for r in recs[:5]:
        lines += ["", f"### {r['id']} ({r['category']}): {r['judge_enh_vs_raw']['verdict'].upper()}", "", f"**Original:** {r['prompt']}", "",
                  "**RePrompt:**", "", "```", r["enhanced"], "```", "", f"*Judge:* {r['judge_enh_vs_raw']['reason1']}"]

    (run / "report.md").write_text("\n".join(lines), encoding="utf-8")

    # Blinded human-evaluation sheet (randomized A/B) + answer key
    rng = random.Random(42)
    with (run / "human_eval.csv").open("w", newline="", encoding="utf-8") as f, (run / "human_eval_key.csv").open("w", newline="", encoding="utf-8") as k:
        wf, wk = csv.writer(f), csv.writer(k)
        wf.writerow(["id", "user_request", "user_profile", "response_A", "response_B", "your_choice (A/B/tie)", "notes"])
        wk.writerow(["id", "A_is", "B_is"])
        for r in recs:
            pair = [("raw", r["resp_raw"]), ("reprompt", r["resp_enh"])]
            rng.shuffle(pair)
            wf.writerow([r["id"], r["prompt"], r.get("profile", ""), pair[0][1], pair[1][1], "", ""])
            wk.writerow([r["id"], pair[0][0], pair[1][0]])

    print("\n".join(lines[:22]))
    print(f"\nWrote {run / 'report.md'}, human_eval.csv (blinded) and human_eval_key.csv")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
