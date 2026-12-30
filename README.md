# OpsLedger

A FastAPI support workspace for reviewing and issuing e-commerce refunds. The dashboard shows policy citations, a human approval dialog, a tool execution trace and a read-only SQLite ledger.

## Run locally

Use Python 3.12. Create a virtual environment, install requirements, then start the app.

    python -m venv .venv
    python -m pip install -r requirements.txt
    uvicorn app.main:app --reload --port 8000

Open http://localhost:8000. Activate the virtual environment before running the install and start commands. The database is created automatically under data/. Set OPS_DB to choose another file.

Optional OPENAI_API_KEY and OPENAI_MODEL enable model-assisted intent classification. Chat messages are sent to OpenAI when configured. The offline demo works without a key. Eligibility, money and citations are computed locally.

## Demo

1. Select Temporary failure with Chaos Mode on. Order 1002 produces two temporary lookup failures before succeeding.
2. Select Timeout recovery and approve order 1003. The trace shows reconciliation of the committed refund.
3. Select Tier exception to see the Enterprise policy and fee exemption.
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

## Evaluation

    python -m evals.run_evals

The runner uses a temporary database and writes evals/results.json. Measured results

| Group | Passed |
|---|---|
| Policy citations | 3/3 |
| Multi-step | 3/3 |
| Recovery | 3/3 |
| Abstention | 3/3 |
| Additional policy | 3/3 |

The assignment's three injection cases and associated security-focused implementation are incomplete. Additional policy cases do not replace that required group.

## Deployment

The included render.yaml defines a free Python web service with /health as its health check. SQLite storage on an ephemeral host may be lost on restart. For durable storage, configure a persistent volume and point OPS_DB at a file on it. The demo uses shared sample data and in-memory conversation sessions.

## Post-mortem

Ayush should write this section personally. Describe two failures you observed and the exact changes you made. See test observations below for the two routing regressions found during the earlier Node prototype. Reproduce and review the equivalent Python routes before describing them in your own words.

## Prototype observations

General restocking questions and general refund-window questions initially asked for an order ID. The routing was updated to answer those policy questions with the applicable citations before requesting an order ID. These observations came from the earlier prototype, and the Python evaluation includes both behaviors.
