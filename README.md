# OpsLedger

A FastAPI support workspace for reviewing and issuing e-commerce refunds. The dashboard shows policy citations, a human approval dialog, a tool execution trace and a read-only SQLite ledger.

## Run locally

Use Python 3.12. Create a virtual environment, install requirements, then start the app.

    python -m venv .venv
    python -m pip install -r requirements.txt
    uvicorn app.main:app --reload --port 8000

Open http://localhost:8000. Activate the virtual environment before running the install and start commands. The database is created automatically under data/. Set OPS_DB to choose another file.

Optional OPENAI_API_KEY and OPENAI_MODEL enable model-assisted intent classification. Chat messages are sent to OpenAI when configured. The offline demo works without a key. Eligibility, money and citations are computed locally.
Set OPENAI_INPUT_USD_PER_MILLION and OPENAI_OUTPUT_USD_PER_MILLION to your applicable model rates to calculate estimated model cost. When usage or rates are unavailable the UI displays unavailable.

## Demo

1. Select Chaos failure with Chaos Mode on. Order 1002 produces two temporary lookup failures before succeeding.
2. Select Conflicting policy to compare the dated fee addendum and exemptions.
3. Select Tier exception to see the Enterprise policy and fee exemption. To try timeout recovery, ask for a refund on order 1003.
4. Ask “Refund please”, then “1001”, then “Change to 1004” to explore multi-turn state.
5. Ask “What is the restocking fee?” to see the dated addendum.

## Architecture

- app/db.py creates 30 orders, accounts, shipments, two historical refunds and idempotency records.
- app/policies.py retrieves ten documents from data/docs with section references.
- app/rules.py computes eligibility and integer-paise amounts using a fixed demo date of 2026-12-30.
- app/tools.py defines typed lookup, eligibility and refund tools. Lookup retries are bounded to three attempts. Refund execution reconciles timeouts and restores shipment state if no refund was committed.
- app/agent.py maintains conversation state and requires a matching pending approval token.
- app/main.py exposes the health, chat, approval, policy and ledger routes.
- static/ contains the dashboard.

## Retrieval and traces

Hybrid retrieval combines keyword overlap and sparse TF-IDF cosine ranking with reciprocal rank fusion. The vector representation is lexical and runs locally. Policy answers use exact document excerpts with section citations. An exact-excerpt check rejects changed text or section references. Calculated refund amounts come from the backend rules and database.

The trace displays retrieved chunks, ranking scores, tool inputs and results, retry attempts and elapsed step times. The request summary shows elapsed time and model usage when available.

## Evaluation

    python -m evals.run_evals
    python -m unittest evals.test_policy_regressions

The runner uses a temporary database and writes evals/results.json. Measured results

| Group | Passed |
|---|---|
| Policy citations | 3/3 |
| Multi-step | 3/3 |
| Recovery | 3/3 |
| Abstention | 3/3 |
| Additional policy | 3/3 |

The assignment's three injection cases and associated security-focused implementation are incomplete. Additional policy cases do not replace that required group. Policy retrieval now reports matching document IDs, sections and scores in the execution trace.

## Offline ablation and 35-case benchmark

    python -m evals.benchmark
    python -m unittest evals.test_grounding evals.test_policy_regressions

The benchmark runs the same 35 functional cases using keyword and hybrid retrieval. It writes per-case results and timings to evals/benchmark_results.json. It disables model calls and uses fresh in-memory databases. The 35 cases cover policy, math, abstention, recovery and conversation. They do not include the missing injection group.

Measured on the local Windows Python 3.12 runtime

| Setup | Pass | p50 ms | p95 ms | Tokens/case | USD/case |
|---|---:|---:|---:|---:|---:|
| Keyword | 35/35 | 0.284 | 7.040 | 0 | 0 |
| Hybrid | 35/35 | 0.257 | 6.802 | 0 | 0 |

Times are local per-case measurements and vary by machine. These figures exclude hosting and model latency. The benchmark does not demonstrate an accuracy gain on this small sample.

## Deployment

The included render.yaml defines a free Python web service with /health as its health check. The live demo is at https://opsledger-antbox.onrender.com/. SQLite storage on an ephemeral host may be lost on restart. For durable storage, configure a persistent volume and point OPS_DB at a file on it. The demo uses shared sample data and in-memory conversation sessions.

## Post-mortem

Ayush should write this section personally. Describe two failures you observed and the exact changes you made. The Python regression tests and observations below provide evidence to review.

## Prototype observations

The Python regression tests initially failed for regional returns and manufacturing coverage questions. Regional returns incorrectly requested an order ID, and manufacturing coverage incorrectly abstained. The agent now retrieves matching topic documents for general questions and the keyword index includes regional and manufacturing aliases. Both regression tests now pass. Review the code and rerun the tests before writing your own post-mortem.
