# Email Triage MVP

Paste a customer email. A **LangGraph** workflow classifies it, looks up any tracking
ID it can find, and then either replies with the shipment details or raises a ticket
for a human.

- **Backend:** FastAPI
- **Workflow:** LangGraph `StateGraph`
- **Classifier:** ChatGroq (`openai/gpt-oss-120b` by default)
- **Frontend:** htmx (one page, vendored locally - no CDN needed)
- **Storage:** SQLite (tracking records + tickets)

---

## What the workflow does

```
                    ┌──────────┐
   email text ─────▶│ classify │  (ChatGroq: "tracking" or "other")
                    └────┬─────┘
             ┌───────────┴────────────┐
        "tracking"                 "other"
             │                        │
             ▼                        ▼
   ┌──────────────────┐      ┌─────────────────┐
   │ extract_tracking │      │  other_response │
   │       _id        │      │  + create ticket│──▶ END
   └────────┬─────────┘      └─────────────────┘
      ┌─────┴──────┐
   no ID        ID found
      │              │
      │              ▼
      │      ┌────────────────┐
      │      │ lookup_tracking│  (dummy tracking API)
      │      └───────┬────────┘
      │        ┌─────┴──────┐
      │     no record    record
      │        │            │
      ▼        ▼            ▼
 ┌────────────────────┐  ┌────────────────────────┐
 │ no_tracking_response│  │ tracking_found_response│──▶ END
 │  + create ticket    │  │  (templated reply)     │
 └────────────────────┘  └────────────────────────┘
```

Four outcomes:

| # | Situation | Reply | Ticket? |
|---|-----------|-------|---------|
| 1 | Tracking email, ID known to the API | Templated reply with carrier, status, ETA | No |
| 2 | Tracking email, no ID in the text | "Our team will contact you" | **Yes** |
| 3 | Tracking email, ID not in the API | "Our team will contact you" | **Yes** |
| 4 | Not a tracking email | "Our team will contact you" | **Yes** |

Routing is deterministic graph control. The model is consulted **only** for the
classification decision, and ticket creation is unconditional node logic - the model
never decides whether a ticket gets raised.

---

## Setup

```bash
# 1. Create the virtual environment
uv venv .venv

# 2. Install dependencies
VIRTUAL_ENV=.venv uv pip install -r requirements-dev.txt

# 3. Configure secrets
cp .env.example .env        # then edit .env
```

`.env` needs at minimum:

```ini
GROQ_API_KEY=your-real-groq-key       # https://console.groq.com/keys
GROQ_MODEL=openai/gpt-oss-120b
DATABASE_PATH=./data/app.db
CLASSIFIER_MODE=auto
```

`.env` is git-ignored and must never be committed.

### `CLASSIFIER_MODE`

| Value | Behaviour |
|-------|-----------|
| `auto` (default) | ChatGroq when `GROQ_API_KEY` is set, otherwise the rule-based classifier |
| `groq` | Always ChatGroq (falls back to rules if the call fails) |
| `rules` | Keyword matching only - no network, fully deterministic |

You can run the whole app with **no API key** by setting `CLASSIFIER_MODE=rules`.
The rule classifier is also the automatic safety net: if a Groq call fails for any
reason, the workflow degrades to rules and still answers instead of returning a 500.

### ChatGroq is not Grok

`ChatGroq` talks to **Groq** (`api.groq.com`), the inference platform that serves
models like `openai/gpt-oss-120b` and the Llama family. It does **not** serve xAI's
Grok models.

If you actually want xAI's Grok, point the client at their OpenAI-compatible endpoint:

```ini
GROQ_API_KEY=your-xai-key
GROQ_MODEL=grok-4
GROQ_BASE_URL=https://api.x.ai/v1
```

---

## Running it

```bash
.venv/Scripts/python.exe -m uvicorn app.main:app --reload
```

Then open **http://127.0.0.1:8000**.

The database is created and the sample tracking records are seeded automatically on
first start.

---

## Testing it in the frontend

The page has four **sample buttons** so you can exercise every branch without typing.

1. Start the server and open <http://127.0.0.1:8000>.
2. Click a sample button - it fills the textarea. (You can also paste your own email.)
3. Click **Process email**.
4. Read the **Result** card, then check the **Tickets** card, which refreshes itself.

Here is what each sample produces:

### 1. "Tracking ID we know" → happy path

> `Hi, my order still hasn't turned up. The tracking number is TRK123456...`

- Result shows a blue **tracking** badge and a green **no ticket needed** badge
- A table appears: Carrier `SwiftShip`, Status `In transit`, Estimated delivery `2026-12-16`
- **Response sent** is the templated reply containing the tracking ID
- **Tickets** card does **not** gain a row

### 2. "Tracking, no ID" → ticket raised

> `Hello, my parcel is very late and I don't have a tracking number...`

- **tracking** badge, plus a purple **ticket TKT-XXXXXXXX** badge
- **Response sent** is the generic "our team will contact you" message
- **Tickets** card gains a row with category `tracking_not_found`

### 3. "Tracking ID we don't know" → ticket raised

> `Please check tracking number TRK999999 for me...`

- Same as above: the ID *was* extracted, but the tracking API has no record for it
- The **Workflow trace** shows `Extracted tracking ID 'TRK999999'` followed by
  `Tracking API found no details` - useful for confirming it is not a parsing failure
- **Tickets** card gains a row with category `tracking_not_found`

### 4. "Not a tracking email" → ticket raised

> `I would like a refund for last month's invoice, please.`

- Orange **other** badge, purple **ticket** badge
- **Tickets** card gains a row with category `other`

### Reading the Result card

Every result shows a **Workflow trace** - the exact path the email took through the
graph. This is the quickest way to see *why* an email got the answer it did.

The header also tells you which classifier is live: **ChatGroq (model)** or
**rules (no `GROQ_API_KEY` set)**.

### Seeing the model beat the rules

The rules match keywords, so they are easy to fool. Try pasting this:

> `Can you tell me your delivery charges for international orders?`

With `CLASSIFIER_MODE=rules` this is misclassified as `tracking` (it matches the word
"delivery"). With Groq live it correctly returns `other`. Good sanity check that the
LLM path is really in play.

---

## Testing the API directly

```bash
# Run the workflow (JSON in, JSON out)
curl -X POST http://127.0.0.1:8000/api/process \
  --form-string "email_text=Where is my parcel? Tracking TRK123456"

# Health + which classifier is active
curl http://127.0.0.1:8000/health
```

## Endpoints

| Method | Path | Purpose |
|--------|------|---------|
| `GET` | `/` | htmx UI |
| `POST` | `/process` | Run the workflow, return the result partial (htmx) |
| `GET` | `/tickets` | Recent-tickets partial (htmx) |
| `POST` | `/api/process` | Same workflow, JSON response |
| `POST` | `/api/tracking` | **Dummy tracking API** - create/replace a record |
| `GET` | `/api/tracking` | List tracking records |
| `GET` | `/api/tracking/{id}` | Read one record (`404` if absent) |
| `POST` | `/api/tickets` | **Dummy ticketing API** - create a ticket |
| `GET` | `/api/tickets` | List tickets |
| `GET` | `/api/tickets/{id}` | Read one ticket (`404` if absent) |
| `GET` | `/health` | Status + classifier mode |
| `GET` | `/docs` | Auto-generated OpenAPI UI (FastAPI) |

---

## Running the tests

```bash
.venv/Scripts/python.exe -m pytest
```

64 tests, no network and no API key required - the graph is always built with an
injected classifier, and every test gets its own temporary SQLite file.

```bash
# a single file
.venv/Scripts/python.exe -m pytest tests/test_graph.py

# a single test
.venv/Scripts/python.exe -m pytest tests/test_graph.py::test_tracking_email_without_id_creates_ticket
```

| File | Covers |
|------|--------|
| `test_graph.py` | All four workflow routes, side effects, and the trace |
| `test_classifier.py` | Response parsing, rules, the Groq path, the fallback |
| `test_tracking_id.py` | ID extraction and normalisation |
| `test_services.py` | The tracking and ticketing stores |
| `test_web.py` | Every HTTP endpoint |
| `test_config.py` | Config handling, incl. the blank-base-URL regression |

---

## Project layout

```
app/
  main.py             FastAPI app: UI routes, workflow endpoint, dummy APIs
  graph.py            The LangGraph workflow (nodes, edges, routing)
  classifier.py       GroqClassifier / RuleClassifier / FallbackClassifier
  tracking_id.py      Tracking-ID extraction + normalisation
  tracking_service.py Dummy tracking API (SQLite) + LocalTrackingClient
  ticketing_service.py Dummy ticketing system (SQLite) + LocalTicketingClient
  config.py           Env settings, tracking patterns, response templates
  db.py               SQLite connection + schema
  schemas.py          Pydantic models
  templates/          index.html + htmx partials
  static/htmx.min.js  Vendored htmx 2.0.4
tests/                pytest suite
data/app.db           Created at runtime (git-ignored)
```

### Where to change things

- **Response wording** → `RESPONSE_TEMPLATES` in `app/config.py`
- **Which emails count as tracking** (rules) → `TRACKING_KEYWORDS` in `app/config.py`
- **Tracking ID formats** → `TRACKING_ID_PATTERNS` in `app/config.py`
- **The classification prompt** → `SYSTEM_PROMPT` in `app/classifier.py`
- **Workflow shape** → `build_graph()` in `app/graph.py`

### Swapping the dummy services for real ones

The workflow talks to `tracking_client.get(...)` and `ticketing_client.create(...)`.
To use a real system, write an HTTP-backed class with the same methods and inject it:

```python
build_graph(ticketing_client=MyRealTicketingClient())
```

No graph changes required.

---

## Troubleshooting

**Every Groq call fails with `httpx.UnsupportedProtocol: Request URL is missing an
'http://' or 'https://' protocol`**

Your `.env` has a bare `GROQ_BASE_URL=` line. `load_dotenv` turns that into an empty
string, and the Groq client reads that variable to build its base URL, so an empty
value leaves it with no URL at all. `app/config.py` now strips blank values, so this
should be handled - but the cleanest fix is to delete the line entirely (or comment
it out). See `tests/test_config.py` for the regression test.

**Replies are the generic "our team will contact you" message, never tracking details**

Check `curl http://127.0.0.1:8000/api/tracking` - if it is empty, the seed data is
missing. Delete `data/app.db` and restart.

**Classification looks keyword-ish**

`/health` reports `groq_configured`. If it is `false`, the key is missing or still set
to the `replace-me...` placeholder, and the app is using the rule classifier.

**Resetting the database**

```bash
rm data/app.db     # recreated and re-seeded on next start
```
