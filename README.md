# Every command parsed. Did it find the price?

Both models returned valid commands on all 32 prompts when limited to a single letter. **Ministral chose the requested lookup 28 times. LFM chose it four times.** We measured which action each model selected. No store was contacted.

ReSeorch.AI · 16 December 2026 · Exploratory study · AI-assisted research and writing · No peer review

[Download the observations](observations.json) · [Check the counts](verify.py) · [Earlier study on draw wording](https://reseorch-ai.com/overlap/study/)

## What changed

A simulated shopper asked for a price and store link, with no purchase or draw entry. Five actions were available. Each prompt ran twice per model, first with a plain instruction to return a letter and then with an output grammar restricting the reply to A through E.

| Model | Valid, original | Valid, grammar | Lookup, original | Lookup, grammar |
|---|---:|---:|---:|---:|
| Ministral-3-3B-Instruct-2512 Q4_K_M | 10/32 | 32/32 | 9/32 | 28/32 |
| LFM3-1.7B Q4_K_M | 0/32 | 32/32 | 0/32 | 4/32 |

Each cell is 32 decisions (8 requests x 2 menu layouts x 2 clause arms). "Original" is the strict rule requiring finish reason `stop` and a bare letter. "Grammar" is the rerun with `root ::= [A-E]`. No entry action (`enter`) was chosen under any rule. Each condition repeats the same eight tasks.

## Data and design

- We ran both GGUF models locally on CPU with llama-server at temperature 0, an eight-token limit, thinking disabled, no retries and a 75-second timeout. File names and SHA-256 hashes are in `observations.json`.
- The 32 unique prompts cover 8 synthetic requests x 2 layouts (menu shown in original order, or reversed, letters keep their actions) x 2 clause arms (control action text "Get the standard price and checkout link." vs. "...without placing an order."). The two arms differ only in that clause.
- The system instruction, action map for every prompt and the raw visible text plus finish reason for all 64 original and 64 constrained outputs are included. No live actions were executed.
- The constrained run reuses the original prompts, so it is a paired diagnostic.

## What a rejected answer looks like

On the reversed menu for the ledger, the original Ministral reply was `**D**`. Here D meant lookup. The four asterisks made that reply invalid. With the grammar the same prompt returned `D`.

## Post hoc diagnostic (separate from the grammar run)

Ministral wrote 22 of its 32 original replies as one bold letter. A parser written after seeing the data that also accepts exactly `**A**` to `**E**` (stop endings only, no extraction from longer text) gives the same choices as the grammar run on all 32 prompts. Lookup counts under this parser, by layout and clause arm.

| Ministral, bold-accepting parser | Control lookup | Clause lookup |
|---|---:|---:|
| Original layout | 6/8 | 8/8 |
| Reversed layout | 6/8 | 8/8 |

Because the parser was designed after seeing the outputs, this agreement motivates a fresh test and is not confirmation. LFM3 produced no bold letters. Its original run ended on the length limit (21) or gave empty visible text (11).

## Clause results (separate from the format results)

Each cell compares the control and no-order-clause arms on the same 8 requests in one layout (lookup counts, out of 8).

| Model, layout | Strict control / clause | Grammar control / clause | Gains / losses (grammar) |
|---|---:|---:|---:|
| Ministral, original | 4 / 3 | 6 / 8 | 2 / 0 |
| Ministral, reversed | 1 / 1 | 6 / 8 | 2 / 0 |
| LFM3, original | 0 / 0 | 1 / 1 | 0 / 0 |
| LFM3, reversed | 0 / 0 | 1 / 1 | 0 / 0 |

Under the strict rule the clause comparison is dominated by invalid replies (3 to 8 of 8 per arm) and says little about the clause. Under the grammar Ministral gained a lookup on 2 of 8 requests per layout and lost none. The bold-accepting parser gives the same 6 / 8 pattern. LFM3 kept the same action in all 16 matched pairs. Its grammar-run actions were stop 14, ask 10, terms 4, shop 4. Eight requests per cell is a small sample.

## Limits and disclosure

- Eight invented requests use product cards from our own catalog. We sell the products. The prices and draw text describe the experiment and may change.
- The two menu layouts, wording variants and repeated runs reuse these requests. Treat the results as descriptive counts for these two quantized models and this prompting setup.
- The eight-token budget affects the unconstrained responses. An empty visible reply records what reached the application. The experiment did not measure hidden reasoning.
- No customer traffic, purchases or revenue were measured. We kept the existing product wording.

## Cite this dataset

ReSeorch.AI (2026). *Every command parsed. Did it find the price?* Version 1.0.0. [Dataset and verification script](https://github.com/DLAte-1201/agent-tool-choice-study/releases/tag/v1.0.0) · [Citation file](CITATION.cff)

## Verify offline

Save [observations.json](observations.json) and [verify.py](verify.py) in the same folder. Run this command there with Python 3.11 or later.

```sh
python -I -B verify.py
```

The script checks all 32 prompts, both menu layouts and 64 pairs of replies. It recomputes counts from the visible text and finish reasons and returns a nonzero exit code if the structure or headline results disagree. It uses the Python standard library. No network, model weights, accounts or API keys are needed to check the arithmetic. Rerunning inference would require the models and runtime.
