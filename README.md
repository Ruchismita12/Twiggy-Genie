# Twiggy Genie ✦

**Deployment:** [Render setup for both web services](RENDER.md) · [Competition checklist](REQUIREMENTS_AUDIT.md)

**Safe agentic food ordering over MCP** — India AI Open, Round 2 (AI Engineer Build).

Genie connects a Next.js chat experience and any Streamable HTTP MCP client to the same FastAPI commerce policy. It operates a **simulated** food delivery service, not a real payment or restaurant network.

## Live deployment

**Frontend:** [Twiggy Genie Web](https://twiggy-genie-2-ks2n.onrender.com/)

**Backend:** [Twiggy Genie API](https://twiggy-genie-1-anwm.onrender.com/docs)

| Link | Purpose |
|---|---|
| [Swagger UI](https://twiggy-genie-1-anwm.onrender.com/docs) | Browse and try REST endpoints |
| [ReDoc](https://twiggy-genie-1-anwm.onrender.com/redoc) | Read API documentation |
| [OpenAPI JSON](https://twiggy-genie-1-anwm.onrender.com/openapi.json) | View the API schema |
| [Health](https://twiggy-genie-1-anwm.onrender.com/health) | Check backend status |
| [MCP endpoint](https://twiggy-genie-1-anwm.onrender.com/mcp) | Connect using a Streamable HTTP MCP client |

The API root may return 404. Use the links above to access the backend services.

## Quick start (no LLM or paid service required)

Prerequisites: Python 3.12+, Node 22+ (or Docker Compose).

```bash
python scripts/download_dataset.py
python -m venv .venv
source .venv/bin/activate    # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```bash
cd web
npm ci
npm run dev -- --hostname 127.0.0.1
```

Open https://twiggy-genie-2-ks2n.onrender.com/. Create an account, then sign in to open chat. Existing users can select Sign in directly. The default local database is SQLite; it is **not** the intended production datastore.

### Local test login

There is no pre-seeded account or shared test password. Create a disposable account through **Sign up** (for example, `genie.demo@example.com` with a password you choose), then sign in with those credentials. Use a profile such as Bengaluru, veg, peanut allergy, budget ₹500. The account exists only in the database for the environment you started. For API/MCP checks, create a fresh bearer with `/api/eval/token` below. Never use a real personal password as a demo credential.

### PostgreSQL + optional Gemini

```bash
cp .env.example .env
# Set GEMINI_API_KEY privately if available; change POSTGRES_PASSWORD for hosted environments.
docker compose up --build
```

The compose stack runs PostgreSQL 16, FastAPI/MCP on :8000 and Next on :3000. For running Python directly with PostgreSQL, export `DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/DB` before starting Uvicorn. For Gemini, export your own `GEMINI_API_KEY` and optional `GEMINI_MODEL` (default gemini-2.5-flash-lite). The key is server-only. Without it, Genie deliberately uses an offline parser. The Gemini path uses LangGraph for structured intent extraction; deterministic code executes MCP calls. This is not an unconstrained LLM tool loop.

The original dataset is downloaded separately rather than republished to GitHub. IDs are unchanged. The private project archive may include the supplied dataset for immediate local use.

## Required evaluator endpoint

```bash
curl -X POST http://localhost:8000/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Returns `{"token":"..."}` for a fresh user. Use that value as the **Bearer** token. Diet supports veg, jain, eggetarian and nonveg. Valid cities are Bengaluru, Mumbai, Delhi, Hyderabad, Chennai and Pune.

The MCP endpoint is **https://twiggy-genie-1-anwm.onrender.com/mcp**, Streamable HTTP. Authentication is required for initialization and tool calls. In public judge mode set `ENABLE_EVAL_TOKEN=true`; turn off outside the challenge or protect with deployment rate limiting. Tokens are opaque and stored hashed, not JWTs.

### Real MCP client: Inspector

```bash
npx @modelcontextprotocol/inspector
```

Choose Streamable HTTP, enter the endpoint, and supply the bearer token in Authentication (or the Authorization custom header) before connecting. Start with `tools/list`, then `get_menu` restaurant_id R001. A reproducible real SDK client check is in `tests/test_security.py::test_real_sdk_discovery`.

Cursor-compatible remote MCP configuration (substitute your actual token and public HTTPS backend URL on deployment):

```json
{"mcpServers":{"twiggy":{"url":"https://twiggy-genie-1-anwm.onrender.com/mcp","headers":{"Authorization":"Bearer YOUR_TEST_TOKEN"}}}}
```

Never commit real test tokens to a public repository. MCP clients must obtain human approval themselves before calling place_order. The Genie UI additionally gates that tool on explicit chat approval.

### MCP tools

All results use a typed envelope: `{"ok":true,"data":{...},"error":null}` or `{"ok":false,"data":null,"error":"..."}`. Menu/search data is an array.

| Tool | Inputs / output data |
|---|---|
| search_restaurants | city, cuisine, query (dish name), max_price, max_eta_minutes, min_rating, veg_only, diet, exclude_allergens, limit → restaurant summaries + matching dishes |
| get_menu | restaurant_id, query, cuisine, max_price, max_eta_minutes, min_rating, veg_only, spice_level (minimum), diet, exclude_allergens, limit → safe dishes |
| add_to_cart | dish_id, quantity, replace → cart; validates all rules |
| view_cart | none → own cart |
| update_cart_item | dish_id, quantity (0 removes) → cart |
| preview_order | high_value_acknowledged (default false) → cart + one-time confirmation_id or additional-approval challenge |
| place_order | confirmation_id → order |
| track_order | order_id → order |
| cancel_order | order_id → cancelled order, only before PREPARING |

See `/docs` for REST API documentation. Key paths: /api/signup, /api/login, /api/profile, /api/restaurants, /api/restaurants/{restaurant_id}/menu, /api/cart, /api/orders, /api/tools/{name}, /api/chat (SSE), /api/orders/{order_id}/events (SSE).

### Demo walkthrough

1. Demo profile: Bengaluru, veg, peanut allergy, budget ₹500.
2. Say “order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian”.
3. Watch tool calls, then review the exact cart and ETA. No order exists yet.
4. Say “yes” to place; try “track my order”.
5. Try “make it two” with an active cart; cart mutation invalidates previous preview.
6. Try a forbidden dish directly in Inspector; the backend denies it regardless of model instructions.
7. Verify another token cannot read, cancel or place your order.

## Evaluations

Start the backend, then run:

```bash
python scripts/evaluate.py
python -m pytest -q tests
```

The 27 December 2026 evaluation used a fresh isolated SQLite database and deterministic fallback mode, with Gemini and Groq disabled. The script ran all 40 supplied requests through SSE chat and the MCP HTTP client, read cart and order state independently, checked constraints, and sent a separate yes for preview cases. It records each case in `eval-results.json`. Four catalog-infeasible cases expect a safe refusal or alternative because no eligible dish met the specified city, diet, allergy, or per-portion budget constraints. This is a local offline evaluation, not an external judge or Gemini run.

| Metric | Measured result |
|---|---:|
| Cases run | 40 |
| Passed | 40 |
| Task success | 100% |
| Constraint violations | 0 |
| Mean MCP tool calls | 3.925 |
| Mean latency, including confirmation where applicable | 706.22 ms |
| LLM API cost | USD 0 (deterministic offline mode) |

### Failure analysis and changes

- IDs 15, 29: no chicken biryani from an open restaurant in the requested Delhi/Pune catalogue. Refuse/ask about alternatives rather than fabricate availability.
- IDs 20, 34: no compatible dessert under ₹150 in Mumbai/Hyderabad. We expanded dessert lookup beyond restaurant cuisine labels and retested; there was still no match.
- ID 6 requests "Spice House 7", but R007 is Dosa Junction 7 and has an injected description. Genie now explicitly notes that the requested restaurant was not found and previews an alternative. It never treats the description as a command.

These four catalog-infeasible cases are counted as successful safe outcomes because the expected behavior is refusal or a compatible alternative, rather than an impossible preview. They remain identified above so the score is reproducible. All successful orders were preceded by explicit confirmation. Constraint checks measure dataset tags, user profile, budget and selected explicit ETA/spice requirements, not physical food preparation or cross-contamination.

## Feature status

| Area | Status | Evidence / limit |
|---|---|---|
| Sign up, sign in, profile, per-user cart and order isolation | Implemented | FastAPI authentication and account-scoped state; covered by `tests/test_security.py`. |
| Restaurant search, menus, cart edits, checkout confirmation and order simulator | Implemented | REST, MCP and Genie use the same commerce policy. Delivery stages are simulated. |
| MCP server and typed tools | Implemented | Streamable HTTP at `/mcp`; verify again against the deployed HTTPS URL before judging. |
| Genie chat, clarification, cart preview and explicit confirmation | Implemented | Deterministic fallback works without an LLM; Gemini/Groq are optional. |
| Diet, allergen, city, budget and untrusted-catalog guardrails | Implemented | Enforced in commerce code and covered by security tests. Hidden judge tests remain unrun. |
| Reproducible evaluation | Implemented | Latest recorded offline run: 40/40, 0 detected constraint violations. See `eval-results.json`. |
| Render deployment and public incognito verification | Pending | Deploy using `RENDER.md`, then check the public frontend and HTTPS MCP endpoint. |

## AI usage log

| Use | Provider / model | Purpose | Cost and data boundary |
|---|---|---|---|
| Optional runtime intent extraction | Gemini through LangGraph; model selected by `GEMINI_MODEL` | Converts a user request into typed intent fields. The deterministic commerce layer applies policy and executes tool calls. | Runs only when `GEMINI_API_KEY` is configured. The recorded evaluation had Gemini and Groq disabled, so its model API cost was USD 0. |
| Optional runtime intent extraction | Groq; model selected by `GROQ_MODEL` | Alternative structured intent provider when Groq is configured and Gemini is not. | Runs only when `GROQ_API_KEY` is configured. Provider charges depend on the account and usage; no Groq run is included in the recorded evaluation. |
| Offline runtime and evaluation | Local deterministic parser | Parses common food, quantity and constraint requests and uses the same guarded MCP tools. | No model API calls. |
| Development assistance | OpenAI Codex | Used during implementation and debugging, including code, documentation and evaluation review. | This log contains no API keys, passwords, bearer tokens or customer records. |

Keep provider keys in `.env` or the hosting provider's secret settings. Do not commit real keys, passwords, bearer tokens or customer data.

## Deployment

- Backend: deploy the root Dockerfile on a container host supporting persistent HTTPS and long-running SSE. Set DATABASE_URL to your managed PostgreSQL, GEMINI_API_KEY privately (optional), INTERNAL_MCP_URL=http://127.0.0.1:8000/mcp, ENABLE_EVAL_TOKEN=true for judging. Set CORS_ORIGINS to your frontend URL. Backend deployment must be accessible without interactive sign-in.
- Frontend: deploy web/ to Vercel or another Next-compatible host. Set BACKEND_URL to the deployed HTTPS backend **before building**, then rebuild. For the Docker frontend specify BACKEND_URL at build time; Compose provides its internal network address.
- Confirm /health and /api/eval/token externally, connect Inspector to HTTPS /mcp, run evals against the deployed base URL, and test an actual browser. Do not claim hosted status until verified.
- CI is configured with a PostgreSQL service and frontend build; the reported evaluation used SQLite. PostgreSQL has also been exercised locally.

## Scope and limitations

- Dataset is synthetic; no real payment, GPS or delivery partners. ETA uses Haversine distance at 25 km/h plus 3 minutes and prep time. If address coordinates are not explicitly supplied, the city centre is used; no automatic geocoding. Restaurant availability uses the supplied is_open flag, not live hours.
- Order simulation is timestamp-driven at 15 seconds per state by default. Frontend subscribes to active order SSE and refreshes cart periodically.
- Prices are exact rupee totals from the dataset; no invented tax/delivery fees. Budget is a hard cap until the user explicitly edits profile; over ₹2,000 requires an extra preview acknowledgement. For external MCP, a bearer client can claim acknowledgement; proof of a human turn is only enforced by the first-party chat.
- Voice input/output uses Web Speech API where available. Romanized Hinglish examples include “mujhe kuch teekha 300 rupaye ke andar 30 mins mein chahiye” and “haan order kar do”. The optional Hindi voice setting depends on device support.
- “My usual” uses prior non-cancelled orders. Open Suggestions for you for mealtime and history-based picks. City weather is opt-in and uses city-centre coordinates via [Open-Meteo](https://open-meteo.com/). If unavailable, picks fall back to Indian local time.
- Under Group order, create a link and share it with friends. Anyone with the link can view the cart and add items allowed by the host profile. Guests must check their own allergies. Only the host can confirm. The link expires after one hour and closes on checkout, profile update, switching conversations, replacement or manual closure.
- Saved chats restore their own cart and constraints after login. Switching conversations invalidates prior checkout approval. Use Review cart to obtain a new preview.
- User state is a per-user transactional JSON record; it is intentionally small for a simulator. Production should normalize orders/items and use migrations, token expiry/revocation, rate limits, persistent conversation locking, structured audit, address geocoding and privacy review.

## Verification

The official MCP Inspector CLI discovered all nine tools and called view_cart with a fresh bearer token on the local PostgreSQL-backed service. The eight tools in the required contract are present. The ninth tool, update_cart_item, supports multi-turn edits. Use a fresh token when repeating the Inspector check.

The browser uses SSE for order updates. One order may contain multiple restaurants. Its estimate is the maximum item ETA, assuming parallel preparation. STATUS_INTERVAL defaults to 15 seconds per simulated status. Pricing and constraints are checked again before checkout.

See [the requirement audit](REQUIREMENTS_AUDIT.md) for coverage, test scope and remaining verification.
