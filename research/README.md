# Does RePrompt make the same model better? A benchmark protocol

## Research question

> Holding the model fixed, does rewriting the user's prompt with RePrompt produce responses that serve the user's **original** intent better? Does adding a user context (profile/memory) help further?

Related work: *Black-Box Prompt Optimization* (Cheng et al., ACL 2024) reports +8.8–22% win-rate gains on GPT-3.5/4, Claude-2 and Llama-2 from prompt rewriting alone. RePrompt differs from that work in four ways: it is a zero-training meta-prompt, it uses a personal context memory, it adapts to the target model, and it targets latency under 2 seconds. Those differences are what this study measures.

## Conditions

| | Prompt sent to the target model |
|---|---|
| **A: Raw** | exactly what the user typed |
| **B: RePrompt** | RePrompt rewrite, no personal context |
| **C: RePrompt + context** | RePrompt rewrite with the user's profile (items that have a `profile`) |

The target model, its system prompt ("You are a helpful assistant.") and its sampling settings are identical across conditions.

## Evaluation

- **Pairwise LLM judge** (B vs A, C vs A). The judge sees the *original* request and the user profile, but never the rewritten prompt, so a rewrite cannot "win" by changing the task.
- **Position-bias control.** Every pair is judged twice with the order swapped. If the two verdicts disagree, the result counts as a tie.
- **Self-preference control.** Use a judge from a different model family than the target (and ideally than the enhancer).
- **Length-bias control.** The judge is told not to reward length, and the report shows response lengths so reviewers can check.
- **Statistics.** Win rate = (W + ½T)/n with a 5,000-sample bootstrap 95% CI, plus an exact two-sided sign test (ties excluded).
- **Optional absolute rubric** (`--rubric`): helpfulness, correctness, relevance, completeness and clarity, each scored 1–10.
- **Human evaluation.** `report.py` writes `human_eval.csv` (blinded, randomized A/B) and `human_eval_key.csv`. Use 2–3 annotators and report agreement (Cohen's/Fleiss' κ) and the agreement between humans and the judge.

## Dataset

`datasets/prompts.jsonl` holds 40 realistic, under-specified prompts across 9 categories (coding, writing, learning, analysis, planning, brainstorm, research, math, general). Nine of them include a `profile` for the context experiment. To add your own, write one JSON object per line: `{"id", "category", "prompt", "profile"?}`. For a paper, also collect real prompts from users (with consent), and consider public sets such as the AlpacaEval, Dolly or BPO test sets.

## Running

Requires Python 3.9+ and no packages.

```bash
cd research
# keys for whatever providers you use:
export GROQ_API_KEY=...      # Windows: set GROQ_API_KEY=...
export GEMINI_API_KEY=...

# offline smoke test (no API calls)
python run_benchmark.py --enhancer mock:x --target mock:x --judge mock:x --out results/smoke --limit 5

# real run: small target model, different-family judge
python run_benchmark.py \
  --enhancer groq:openai/gpt-oss-120b \
  --target   groq:openai/gpt-oss-20b \
  --judge    gemini:gemini-2.5-flash \
  --rubric --out results/llama8b
python report.py results/llama8b      # -> results/llama8b/report.md
```

### Claude and ChatGPT as targets (cross-judged)

Each model is judged by the *other* family, which avoids self-preference. `--style auto` picks the Claude style for `anthropic:*` targets and the ChatGPT style for `openai:*` targets.

```bash
export ANTHROPIC_API_KEY=...  OPENAI_API_KEY=...  GROQ_API_KEY=...
# Claude as target, judged by an OpenAI model
python run_benchmark.py --enhancer groq:openai/gpt-oss-120b --target anthropic:claude-sonnet-5-5 \
       --judge openai:<openai-model> --rubric --out results/claude
# ChatGPT model as target, judged by Claude
python run_benchmark.py --enhancer groq:openai/gpt-oss-120b --target openai:<openai-model> \
       --judge anthropic:claude-opus-5-5 --rubric --out results/chatgpt
python report.py results/claude && python report.py results/chatgpt
```

Replace `<openai-model>` with the exact OpenAI model ID you want to test. Add `--style chatgpt+reasoning` when the OpenAI target is a reasoning model, to match the Thinking style the extension uses in the browser.

Notes on Claude via the API:
- Claude 5.x models reject `temperature`, so the harness never sends it.
- Their thinking stays at the API default when they are the target or judge, which is the closest match to claude.ai. Only the enhancer role gets low-effort, fast settings.
- A safety refusal is recorded as a failed item instead of silently switching to a fallback model. A fallback would change which model is being measured.

Runs are resumable: re-running the same `--out` skips finished items. Use `--style claude|chatgpt|gemini|reasoning` to test model-specific styles, and `--mode light|balanced|detailed` for ablations.

## Suggested experiment matrix for a paper

1. **Main result:** 3–4 targets (a small open model, a mid open model, GPT-class, Claude-class) × condition A vs B.
2. **Context ablation:** C vs B vs A on profile items. Expand to 50+ profile items for power.
3. **Mode ablation:** light vs balanced vs detailed. This shows where extra structure stops helping.
4. **Target-style ablation:** matched style vs generic style for each target.
5. **Latency:** report the median and p90 enhancement time per provider, to support the "under 2–3 s" claim.
6. **Human study:** compare judge vs human agreement on a 100-item subset.

## Threats to validity

- An LLM judge is a proxy, so confirm with human evaluation.
- Small n gives wide CIs. Use 200+ items for headline claims.
- Model versions drift, so record exact model IDs and dates (they are stored in `config.json` of each run).
- Gains are expected to be largest for vague prompts and smallest for already well-specified ones. Report results by category rather than only the average.
