# Architecture

## A refund, step by step

```mermaid
sequenceDiagram
    actor C as Customer
    participant N as n8n
    participant A as API + agent
    participant D as PostgreSQL
    actor M as Admin
    C->>N: "My keyboard is broken, refund please"
    N->>A: POST /telegram/message
    A->>D: get_order, request_refund
    Note over A,D: Code checks owner, status,<br/>7-day window, and amount
    A-->>N: Reply + pending refund
    N-->>C: "Submitted, waiting for the admin"
    N->>M: Refund details + Approve / Reject
    M->>N: Approve
    N->>A: POST /telegram/decision
    A->>D: Save decision once
    N-->>M: Buttons removed, decision shown
    N-->>C: "Your refund was approved"
```

## The agent loop

```mermaid
flowchart LR
    S([Message]) --> L[Model]
    L -->|tool call| T[Run tool] --> L
    L -->|answer| V{Claim backed<br/>by a tool?}
    V -->|yes| R([Reply])
    V -->|no, first time| F[Discard answer,<br/>require a tool] --> L
    V -->|no, again| H([Offer a human])
```

At most 6 model calls per message. The model has five tools:

| Tool | Purpose |
|---|---|
| `list_orders` | The customer's latest orders |
| `get_order` | One order, with items, tracking, and refund eligibility |
| `request_refund` | Create a pending refund, if the rules allow it |
| `create_ticket` | Hand the request to a human |
| `search_policy` | Search the policies currently in force |

## Policy search

1. Each `##` section in [api/policies](../api/policies) becomes one chunk, with its effective dates.
2. A question is searched by meaning (multilingual MiniLM embeddings in pgvector) and by words (PostgreSQL
   full-text search with the Indonesian configuration).
3. Reciprocal rank fusion merges both lists, and the best 6 sections go to the model.
4. The model cites section codes. Code turns valid ones into the source line.

## Trust boundaries

| Risk | Protection |
|---|---|
| A message talks the model into breaking a rule | Rules are checked in code. No tool approves refunds or changes amounts |
| Reading another customer's data | Customer ID is bound on the server. Foreign keys tie refunds and tickets to the order's owner |
| Someone else presses the admin buttons | The API checks the sender's Telegram ID |
| A decision is pressed twice | Only a pending refund can change |
| A bug in the API damages data | Its database role can read, add refunds, tickets, and messages, and update only decision fields |
| Exposed services | All ports are bound to `127.0.0.1`. The API requires an internal key |

## Repository layout

| Path | Contents |
|---|---|
| `api/app` | API, agent, tools, business rules, Telegram poller |
| `api/policies` | Policy documents in Markdown |
| `api/tests` | Unit tests, evaluation cases, fake Telegram and Groq servers |
| `db/init` | Schema, constraints, and the restricted database role |
| `n8n` | Workflows and the script that installs them |
| `evals` | Saved evaluation results |
