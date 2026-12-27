# Architecture — Twiggy Genie

## Trust boundaries

```mermaid
flowchart TD
  A[External MCP assistant] -->|Bearer /mcp| M[Official MCP SDK]
  U[Genie Next.js] -->|Bearer + SSE| F[FastAPI]
  F --> G[Genie intent planner]
  G -->|Optional LangGraph + Gemini structured intent| P[Validated plan]
  P -->|Real MCP SDK client| M
  M --> C[Commerce policy]
  F --> C
  C --> S[(PostgreSQL or local SQLite)]
  C --> D[Immutable supplied catalogue]
  C --> T[Timestamp order simulator]
  T -->|SSE| U
```

The assistant cannot write database state directly; tool calls enter the same policy layer. Structured model extraction never receives restaurant prose, bearer tokens or confirmation secrets. Gemini is optional; fallback does not call a paid model. The backend does not rely on an LLM for safety or checkout validation.

## Persistence and isolation

users stores a random id, optional unique normalized email, password hash using scrypt, SHA-256 token digest, and transactional JSON state containing validated profile, versioned cart, confirmation challenge, order snapshots and Genie pending review. PostgreSQL acquires SELECT FOR UPDATE on a user record; SQLite uses BEGIN IMMEDIATE. Cart, confirmation and order commit in one transaction. No client may supply a user ID as authority: the bearer selects the record. Password hashes use a unique random salt. Login rotates the token.

The immutable restaurant/dish catalogue is seeded from supplied JSON at startup into ID-keyed database tables and a read-only in-memory index; raw descriptions are never exposed. For future scale use normalized catalog & orders plus indexed search and migration-managed schema. No cross-user cart or order access.

## Confirmation sequence

```mermaid
sequenceDiagram
  participant User
  participant Genie
  participant MCP
  participant DB
  User->>Genie: Request meal
  Genie->>MCP: search, menu, add
  MCP->>DB: Validate diet, allergen, city, budget
  Genie->>MCP: preview_order
  MCP->>DB: Bind random ID hash to user's cart version + expiry
  MCP-->>Genie: Exact preview and confirmation ID
  Genie-->>User: Show cart, total and ETA, then wait
  User->>Genie: Explicit yes
  Genie->>MCP: place_order(confirmation_id)
  MCP->>DB: Lock, recheck safety, consume token, create order
  MCP-->>Genie: PLACED
```

Five-minute expiry, single use, per-user binding and version invalidation prevent replay and stale checkout. An over-₹2,000 cart first creates a challenge tied to cart version, then requires a separate acknowledged preview and final approval. For external MCP clients the server enforces token and challenge validity; it cannot observe whether the user said yes to their external assistant. Genie enforces yes itself. Profile changes clear cart and all confirmation state.

## Decision policy and evaluation

The planner extracts explicit quantity, dish, budget, cuisine, spice, ETA, diet and exclusions. The optional LangGraph/Gemini node returns typed structured fields; deterministic parsing takes precedence for explicit constraints. Safe tools search by exact IDs. Ambiguous requests ask one question. Impossible constraints return refusal/clarification rather than invent food. Cart amendments invalidate old previews. In-chat constraints narrow profile restrictions but never relax them. A true reduction of dietary restrictions requires explicit profile edit.

The eval runner receives intent text and profile only; expected answers are read afterwards to check output. It checks that no order exists before affirmative user turn, then verifies order snapshot equals the preview. Direct security tests also exercise unauthorized calls, closed restaurants, diet/allergy/budget traps, expiry, replay, cross-user isolation, high-value challenges, lifecycle and actual SDK schemas.

## Walkthrough talking points

1. Confirmation IDs live in code because instructions are not access control. A random secret bound to the user and cart version is validated and consumed atomically, even if an external assistant attempts an illegal call.
2. Ask versus act is based on whether explicit constraints can be satisfied unambiguously. Generic cravings and context-free edits ask one question. A viable safe option becomes a preview, not a payment. Over-budget or unavailable orders get a clarification/refusal.
3. Eval failure: dessert constraints in Mumbai/Hyderabad initially searched only Desserts-cuisine restaurants. Expanded to dessert dish names across cuisines, but the dataset still had no compliant option under ₹150; retained the failure instead of breaking constraints.
