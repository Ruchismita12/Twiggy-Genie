# Deploy Twiggy Genie on Render

Use the same GitHub repository for **two Web Services**. Start with the API so its URL is available when Next.js builds. Choose the free instance for both. If the free option is unavailable, stop before accepting any charges.

## 1. API and MCP

In Render, choose **New → Web Service** and select the main branch of Ruchismita12/Twiggy-Genie.

| Setting | Value |
|---|---|
| Name | An available name such as twiggy-genie-api |
| Root directory | Leave blank |
| Runtime | Docker |
| Dockerfile path | ./Dockerfile |
| Health check path | /health |
| Docker command | Leave blank to use the Dockerfile |

Add the following backend environment variables privately in the dashboard.

| Variable | Value |
|---|---|
| DATABASE_URL | PostgreSQL connection string for the deployed app. Use the provider's TLS settings. Use a dedicated database for public judging. |
| ENABLE_EVAL_TOKEN | true for the competition. Disable after judging. |
| GEMINI_API_KEY | Optional Gemini key. Leave blank for offline mode. |
| GEMINI_MODEL | A model enabled for your Gemini key. Omit to use the application default. |
| GROQ_API_KEY | Optional alternative when Gemini is unset. Leave both provider keys blank for zero model charges. |
| GROQ_MODEL | Optional model override for Groq. |
| STATUS_INTERVAL | 15 for the accelerated simulator, in seconds per status. |
| CORS_ORIGINS | Your frontend origin including https and no trailing slash. Update after step 2. |

The Docker command reads Render's PORT and sets INTERNAL_MCP_URL to the same process. The image downloads the competition dataset. Startup creates missing tables and seeds the catalog. A new database starts with no existing user accounts.

Open the service URL followed by /health. Check for status ok, database postgresql, 120 restaurants and 3000 dishes. The root path can return 404. The external MCP URL is the backend origin followed by /mcp.

## 2. Next.js frontend

Create a second **Web Service** from the same repository.

| Setting | Value |
|---|---|
| Name | An available name such as twiggy-genie-web |
| Root directory | web |
| Runtime | Node |
| Build command | npm ci && npm run build |
| Start command | npm run start -- --hostname 0.0.0.0 --port $PORT |
| Health check path | / |
| NODE_VERSION | 22 |
| BACKEND_URL | The complete HTTPS backend origin, without /api or /mcp |

Set BACKEND_URL **before building**. A change requires a rebuild. Keep database and model credentials on the API service only. Copy the final frontend origin into CORS_ORIGINS on the API. Save and redeploy the API.

## 3. Verify before submitting

1. Open the frontend in a private browser. Sign up, send a food request, check the tool trace and confirm a preview. Verify that tracking updates and a repeated confirmation does not duplicate the order.
2. Start a new conversation, sign out, log back in and open the previous thread. Use Review cart for a fresh preview. On mobile, use the conversation selector in the chat header.
3. Create a group link in the cart panel. Open it in a separate private window, add one dish and verify the host sees the change. Close the link and verify the guest cannot add again.
4. Use the backend /docs to POST /api/eval/token. Paste only the returned test token into MCP Inspector's bearer field and connect via Streamable HTTP to the backend /mcp. Verify tools/list and view_cart, then preview and confirm a test cart. Never put the token in a public URL or screenshot.
5. Run the following against a dedicated evaluation database. This creates users and simulated orders, consumes model quota if enabled and replaces the local eval-results.json.

~~~powershell
python scripts/evaluate.py --base https://YOUR-API.onrender.com
~~~

Submit the public repository URL and live frontend URL. Keep the backend URL and Inspector demo ready for the walkthrough. Verify both services are awake before presenting.
