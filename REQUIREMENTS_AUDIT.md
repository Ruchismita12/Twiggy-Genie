# Twiggy Genie requirements audit

Local verification on 25 December 2026 against the supplied Build brief. These are engineering checks, not a prediction of the judges' score.

## Required contract and mandatory capabilities

| Area | Evidence | Limits |
|---|---|---|
| Dataset and evaluation token | The catalog contains 120 restaurants and 3,000 dishes in six cities. POST /api/eval/token creates a fresh account with the JSON profile and returns an opaque bearer token. | Evaluation mode must be enabled for judging. Never publish a working token. |
| M1 · Authentication and profile | Signup and login, saved address, diet, allergy list and budget. Passwords use salted scrypt. Login rotates the bearer. Cart and order access is scoped to the authenticated account. | User state uses a per-account JSON record. Automatic session expiration is outside the current simulator. |
| M2 · Commerce | Restaurant and menu search, vegetarian filter, cuisine, price, rating and ETA. ETA uses preparation, distance-based travel and a buffer. The simulator advances PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED. Closed restaurants are rejected. | The simulator runs faster than wall-clock delivery. City-centre coordinates are the default. |
| M3 · MCP | Streamable HTTP at /mcp. Typed input and output schemas, bearer isolation, preview before checkout, five-minute expiry, replay protection and cart-version invalidation. The official Inspector CLI listed all tools and called view_cart locally. | Repeat the Inspector check against the public HTTPS URL before judging. |
| M4 · Genie | Chat calls the same MCP tools. Tests cover previews, quantity changes, clarification and confirmation. A milder alternative is searched by comparing spice levels. | Edits involving multiple possible cart lines can need clarification. Unavailable combinations can produce refusals. |
| M5 · Guardrails | Commerce checks diet, allergens, budget, availability and cart state. Above ₹2,000 an additional approval is required. The planner does not receive restaurant descriptions. Tests cover malicious descriptions, expired and reused IDs, and cross-user access. | A third-party MCP client is responsible for obtaining real human approval. Hidden judge tests have not been run. |
| M6 · Evaluation | scripts/evaluate.py runs 40 supplied cases via SSE and MCP. README and eval-results.json record success, detected violations, mean calls, latency and cost. | Four requested combinations were unavailable. Zero model cost applies to the offline run only. Paid-provider cost is unmeasured. |

Required tools are search_restaurants, get_menu, add_to_cart, view_cart, preview_order, place_order, track_order and cancel_order. The additional update_cart_item supports quantity edits.

## Good-to-have and bonus features

| Item | Coverage |
|---|---|
| G1 | SSE streams tool events and reply text. The UI shows tool names. Text deltas are produced after planning. |
| G2 | “Usual” uses the most frequently ordered dish from non-cancelled orders, preferring the most recent match on ties. It is checked against current availability and preferences. |
| G3 | Order SSE feeds the live cart panel and an active-order banner in chat. Polling refreshes the order list. |
| Speech in and out | Browser Web Speech controls are implemented. Microphone and speech support depend on the browser. |
| Hinglish | Common Romanized Hindi requests, spice, quantity, price, allergies, tracking and confirmations. Free-form language remains model-dependent. |
| Shared-link group orders | One-hour invite. Guests can search and add eligible items. Checkout stays with the host. |
| Time-of-day or weather suggestions | Indian local mealtime, order history and optional city weather. Mealtime fallback on weather errors. |

The brief does not require a saved conversation list. Signed-in users can also reopen earlier chats and revalidate their carts. Older messages without recorded thread boundaries are grouped together.

## Release checks

- Confirm anonymous access to the public repository and successful CI. The repository was created on 21 December 2026 after the Round 2 announcement.
- Check the hosted frontend and HTTPS backend from a signed-out browser. Verify /health, token issuance, Inspector discovery, preview, confirmation and tracking. A localhost result does not establish hosted availability.
- For the walkthrough, explain the server-side confirmation check, when Genie clarifies, and why dessert requests in Mumbai and Hyderabad were refused despite searching across restaurant categories.
