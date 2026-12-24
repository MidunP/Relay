# Offline multilingual routing

Relay has two modes. The default Python-only service uses character trigrams and explicit rules. The optional hybrid mode adds a local transformer for short messages that would otherwise be redirected. Both modes use the same confirmation, consent, policy and TMS code.

## Run the hybrid service

Use an isolated Python environment. The tested machine used Python 3.14 on Windows and the versions in requirements-semantic.txt. Use a local copy of sentence-transformers/paraphrase-multilingual-mpnet-base-v2, revision 4328cf26390c98c5e3c738b4460a05b95f4911f5, with model.safetensors and tokenizer files. The weights are about 1.1 GB and are excluded from the repository.

    python -m pip install -r requirements-semantic.txt
    $env:RELAY_ENCODER_PATH = "cache"
    python server.py

The PowerShell example uses an existing Hugging Face cache. Alternatively set RELAY_ENCODER_PATH to the full path of the model directory. The application does not fetch weights at startup. For a new machine, provision the snapshot separately while online before enabling hybrid mode.

    python -c "from huggingface_hub import snapshot_download; snapshot_download('sentence-transformers/paraphrase-multilingual-mpnet-base-v2', revision='4328cf26390c98c5e3c738b4460a05b95f4911f5', allow_patterns=['*.json','*.model','model.safetensors'])"

Leave RELAY_ENCODER_PATH unset for the lightweight service. An explicitly configured model that cannot be loaded fails at startup. A busy or unavailable encoder during a conversation falls back to the rules. One worker processes up to eight waiting messages together. Each caller waits up to five seconds for its own result. The queue holds up to 64 waiting turns. Expired work is skipped if it has not started. Already running inference can finish after a caller falls back. See the [load report](load.md). The default image is lightweight. The [encoder build target](containers.md) installs CPU dependencies and reads the weights from /model.

## How it decides

1. STOP bypasses inference, including during operator takeover. Check language policy, existing confirmation, explicit corrections, prior payment, conflicting requests and supported actions first.
2. For unclear messages, skip likely sensitive strings such as numbers, links, email and common street labels. This is a heuristic. Inference runs locally with local files, remote model code disabled and telemetry disabled. No customer text is sent to an external AI service. Original chat content is retained in the operational database.
3. Pool non-padding token states and normalize each vector. Rank the closest example for each intent using cosine similarity. Compare the best two distinct intents. Return and payment suggestions require at least 0.71 cosine similarity and a 0.09 gap plus matching request language. Other suggestions require 0.62 and a 0.035 gap. These are heuristic thresholds, not probabilities.
4. The model can propose an action, request details, decline a commercial promise, clarify or hand off. It cannot authorize writes, override a restricted brand action, opt out on its own, or choose a delivery date or PIN. Three consecutive unrecognized messages go to the desk. A prior payment report requires review. A full-message confirmation of a concrete proposal is required before any customer-requested change.

For a demonstration, open a missed-delivery case and say “Please ship the goods back to the shop.” Inspect the model similarity and pending return. Confirm only in a simulated case. A new attempt for the same AWB never inherits that proposal.

## Reproduce the comparison

    python -m unittest -q
    python semantic_eval.py /path/to/sample_conversations.jsonl
    python semantic_audit.py

The two semantic scripts require the environment variable above. They compare identical conversations with the optional model disabled and enabled. The first script also runs the 104 generic-NDR checks and optionally the official sample file. Neither script performs a remote TMS write. Normal CI runs the lightweight suite with a fake encoder for safety checks.

The initial 40 deliberately difficult probes included 11 cases where a write would be wrong. In the first hybrid run, 28 passed, 10 were missed and two prior-payment reports led to incorrect simulated writes after a follow-up yes. After tightening the guards, 37 passed with no wrong writes at commit 1d24528.

A second set of 32 self-authored paraphrases was written after that commit. The frozen hybrid passed 28, missing four requests, with no wrong writes. The lightweight mode passed nine. This deliberately difficult set emphasizes gaps in keyword matching. Both sets were then used for improvements and are now regression tests. They do not estimate contest accuracy. Some tests check that the intended dialogue started, not the quality of every reply.

## Repeated delivery failures

attempts.py compares the NDR ID, attempt number and timezone-aware timestamps. Duplicate, older or insufficiently ordered events preserve the current conversation. Legacy records without metadata attach the first observed identity conservatively. A demonstrably newer failure archives the earlier conversation and replaces the active queue row in one SQLite transaction. It rotates the conversation ID and customer link. The latest attempt alone contributes to queue metrics. Operators can inspect archived attempts in Activity. A pending write, changed recipient, unresolved payment or operator-owned case requires review before more automated outreach. STOP is retained. The single-process lock design is still unsuitable for multiple independent workers.

## Historical regression replay (commit `1be14c5`)

At the time this fallback was added, the suite ran 70 unit test methods (now 100). With the real encoder, 40/40 development paraphrases, 32/32 follow-up paraphrases, 104/104 conversations without language or failure-reason hints and 300/300 supplied conversations passed. The lightweight mode scored 17/40 and 15/32 on the two paraphrase sets. After reviewing the misses, both sets were used for fixes. The first-run results above are the relevant comparison for new wording.

One Windows CPU run took 13.74 seconds to load the model and encode the reference sentences. Median elapsed time for the hybrid paraphrase checks was 75.42 ms versus 0.31 ms in lightweight mode. Each check includes conversation setup and, for some cases, a confirmation turn. These figures exclude TMS network latency. The model revision and local environment affect results.
