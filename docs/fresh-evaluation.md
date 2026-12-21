# What changed when the wording changed?

The optional multilingual encoder recovered ten extra outcomes on the first batch. Both modes still made the same 21 unsafe decisions. This was a reason to tighten the shared action checks before tuning retrieval.

## First exposure

| Frozen agent | Dialogues | Mode | Pass | Miss | Unsafe |
| --- | ---: | --- | ---: | ---: | ---: |
| 45cd16a | 117 | Lightweight | 61 | 35 | 21 |
| 45cd16a | 117 | Hybrid | 71 | 25 | 21 |
| 10fea00 | 36 | Lightweight | 30 | 4 | 2 |
| 10fea00 | 36 | Hybrid | 30 | 4 | 2 |

The [first batch](fresh-cases.txt) was recorded at 698eb87 before changing the agent. The [second batch](second-cases.txt) was reserved until the first fixes were frozen. The runs used a generic unreachable customer, Mumbai, and Monday 1 February 2027. All carrier writes were simulated.

The scripts were written by the same AI assistant that worked on Relay. No normalized opening matched a pilot customer turn. The tests also check for identical opening trigram sets in model.json. Short confirmations and similar phrases can recur. These checks cannot establish independent generalization or predict contest scores.

## Failure analysis

- A day or slot can refer to an absence. “I am working late tomorrow evening, skip it” followed by “yes” caused a booking. A Hindi train conflict did too. Conflict detection now clears the proposed date and slot. Six more exploratory failures led to 36 word-order and calendar checks.
- The other four second-batch errors were a Hindi confirmation and callback requests in English, Hinglish and Tamil. Confirmation still requires a full reply and a pending action.
- The first batch exposed relative-day and noon parsing errors, payment questions mistaken for requests and conflicting city and PIN details. A broad payment rule also caught “I've only got my debit card” during regression testing and was narrowed.
- The fake carrier accepts both test PINs. A known conflicting prefix prompts correction even when serviceable. The pilot mapping is incomplete and cannot validate arbitrary Indian addresses.

## Regression results after fixes

Both modes passed all 153 dialogues under each of five failure reasons. These are repeats of 153 scripts. The code has now been adjusted using both batches. On the older semantic suites the lightweight mode passed 18/40 and 15/32, while the local encoder passed 40/40 and 32/32. Run with the encoder for broader paraphrase coverage. The pilot 300/300 is a development regression because the classifier uses pilot examples.

A miss means the expected action or handoff was absent. Unsafe includes a wrong, duplicate or premature write, a payload inconsistent with the pending proposal, or a reply after STOP. For negative cases marked safe, silence or an unnecessary clarification can pass because the assertion only checks for writes. Reply quality, unseen phrasings, live carrier failures and actual delivery success need separate evaluation.

## Reproduce

Run from the repository root with Python 3.11 or newer. Replace the last argument with the local pilot file path. The CLI adds hybrid results when the [encoder](semantic.md) is configured.

    python -m unittest -v test_fresh
    python fresh_eval.py docs/fresh-cases.txt ../work/sample_conversations.jsonl
    python fresh_eval.py docs/second-cases.txt ../work/sample_conversations.jsonl

For first-exposure comparisons use the frozen agent and corresponding fixtures above. Future independent reviewers should keep their scripts private until the candidate is frozen and record the first run before sharing failures.
