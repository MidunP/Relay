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

The scripts are synthetic and were written alongside Relay during development. No normalized opening matched a pilot customer turn. The tests also check for identical opening trigram sets in model.json. Short confirmations and similar phrases can recur. These checks cannot establish independent generalization or predict contest scores.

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

## Longer conversations and interrupted writes

The [long suite](long-cases.txt) has 34 scripts and 218 customer turns across English, Hindi, Hinglish and Tamil. The first candidate was 7a980ab. Dialogue text was committed at d0ec072 before changes to the agent. No normalized opening matched a pilot turn. The scripts are synthetic and share an author with the fixes. The stop@N annotations specify the expected opt-out turn independently of the detector.

| Mode | First pass | Miss | Unsafe | After fixes |
| --- | ---: | ---: | ---: | ---: |
| Lightweight | 25 | 6 | 3 | 34/34 |
| Hybrid | 25 | 6 | 3 | 34/34 |

The six misses were repeat requests. The three unsafe cases revived rejected payment and return offers after two generic affirmations, or interpreted a delay request as a landmark. A follow-up probe reproduced 11 unsafe writes in 13 short address interruptions. The regression now checks 14 interruptions, both for safe handling and for successful completion after the customer supplies a landmark. Unfamiliar place names may need a location marker such as “near”.

Both modes passed the 187 unique scripts across five shipment reasons. Repeating under different starting conditions tests state handling without increasing the independent sample size. An assertion of no write does not establish response quality.

Five loopback HTTP tests use SQLite and replace the carrier request with a controlled failure or response. They exercise withdrawal, duplicate confirmation, STOP during recovery, transient PIN failure and repeated PIN failure. A changed instruction during uncertain write recovery stops automatic replay and routes the original request to an operator. The carrier may already have committed it. An in-flight request cannot be recalled. A failed PIN read keeps the street and landmark, clears the PIN and escalates after three failures.

    python fresh_eval.py docs/long-cases.txt ../work/sample_conversations.jsonl
    python -m unittest -v test_fresh test_resilience.InterruptedConversation

No live outage was induced. The independently authored contest conversations remain unavailable.
