# AI Agent Platform with MCP Tools

A small backend platform where a user sends a natural-language request,
an agent decides which tool answers it, and the tool is invoked over the
**real Model Context Protocol (MCP)** — not a REST endpoint relabeled as
"MCP". Built as a resume-worthy project demonstrating backend and
AI-platform engineering: microservices, real MCP tool orchestration,
async task processing, and multi-step agent reasoning.

## 1. Project requirements

Functional:
- Accept a free-text user query over HTTP and return a useful answer.
- Decide, per query, which of three tools is relevant (database lookup,
  knowledge-base search, system metrics) and call it.
- For queries that genuinely need more than one fact, chain tool calls:
  call a tool, inspect its result, decide whether another tool call is
  needed before answering, up to a hard step cap.
- Expose those tools over MCP, so any MCP-compatible client (not just
  this agent) could use them.
- Cache safe-to-cache tool results in Redis.
- Support a slower "report" operation as a background job with
  poll-for-status, instead of blocking the request.
- Log every agent decision (query, tool chosen, latency, cache hit) for
  later inspection.
- Gate all of the above behind a single API-key-authenticated,
  rate-limited entry point.

Non-functional / explicitly out of scope (see [Scope decisions](#8-scope-decisions-what-was-deliberately-left-out)):
Kubernetes, multi-region deployment, service mesh, OAuth2/JWT auth,
horizontal autoscaling, distributed tracing infrastructure.

## 2. Architecture

```
Client
  │  X-API-Key header
  ▼
API Gateway (FastAPI, :8000)
  │  auth + rate limit, then proxies
  ▼
Agent Service (FastAPI, :8001)
  │  1. picks a tool (rule-based router, or Claude tool-use)
  │  2. calls it via MCP, checking Redis cache first
  │  3. looks at the result — done, or does this need another tool call?
  │     (repeats up to MAX_AGENT_STEPS; see "Multi-step tool chaining" below)
  ▼
MCP Tool Server (FastMCP, streamable-HTTP, :9000)
  ├── Database Tool   → MySQL (customers, orders)
  ├── Search Tool      → local knowledge-base corpus
  └── System Metrics   → psutil (live host CPU/mem/disk)

Agent Service ──(enqueue)──▶ Redis ──▶ Worker (RQ)
                                          │ calls MCP Database Tool,
                                          ▼ writes result to MySQL
                                        reports table
Client polls  GET /reports/{job_id}  for the result.
```

Every arrow above is a real network call in the docker-compose stack —
nothing is stubbed at the architecture level.

### Multi-step tool chaining

Most queries need exactly one tool call and stop there. But some
questions genuinely can't be answered from a single tool — "is order 4
eligible for a refund?" needs the order's *current status* (MySQL) AND
the *policy text* for that status (the knowledge base), and which policy
question to even ask depends on what the status turned out to be. That's
real orchestration, not just two independent lookups glued together, and
both agent modes handle it:

- **rule_based**: one hand-written two-step chain
  (`agent._run_eligibility_chain`) — call `db_get_order_status`, branch
  on the returned status to pick which policy question to ask, call
  `search_knowledge_base`, synthesize both results into one answer.
  Deterministic and unit-tested, but this specific chain had to be
  written by hand; it only covers this one query shape.
- **llm**: Claude runs its own multi-turn tool loop against the
  MCP-discovered tool schemas — call a tool, see the result, decide
  whether it has enough to answer or needs another tool, repeat, up to
  `MAX_AGENT_STEPS` (default 3, a hard cap so a query can't loop forever
  deciding it needs "just one more" tool call). This handles the
  eligibility case too, without anyone hand-coding that specific chain —
  and in principle generalizes to chains nobody wrote in advance.

Every response's `steps` array shows the full trace — which tools fired,
in what order, with what arguments and results — not just the final one,
so you can see the reasoning path, not just the answer.

## 3. Technology choices and why

| Choice | Why | Alternative considered |
|---|---|---|
| **FastAPI** for all 3 HTTP services | async-native, automatic OpenAPI docs, minimal boilerplate — the right size for a project this scope | Flask (no native async), Django (too heavy for 3 small services) |
| **`mcp` SDK (official), streamable-HTTP transport** | this is the actual protocol the job description names; streamable-HTTP fits a persistent networked tool server better than stdio, which is built for a client spawning a local subprocess | stdio transport (simpler, but wrong shape for a service other processes call over the network) |
| **MySQL** | relational data (customers → orders) with real foreign keys and JOINs is exactly what the spec asked to demonstrate | PostgreSQL (equally valid; MySQL matches the assignment) |
| **Redis** for cache **and** as the RQ broker | one piece of infrastructure serving two purposes keeps the stack small, and it's a realistic pairing (many real systems use Redis for both) | Memcached (cache-only, would need a second broker for jobs anyway) |
| **RQ** for async jobs | needs only Redis + a worker process; Celery's broker/backend/worker-pool configuration is real complexity a project this size doesn't need to take on | Celery (more powerful, more moving parts to explain) |
| **SQLAlchemy Core (not the ORM)** | the queries here are simple and few; Core gives parameterized SQL and pooling without ORM mapping overhead for 3 tables | SQLAlchemy ORM, raw `pymysql` |
| **Rule-based router by default, LLM tool-use as an opt-in mode (Groq or Claude)** | the whole platform runs and is demoable with zero API keys; the LLM path is there to show real MCP-schema-driven tool selection and chaining when a provider is configured — Groq specifically because its free tier means this is actually runnable without paying anything | LLM-only (would make the project un-runnable without a key) |
| **Docker Compose, not Kubernetes** | 6 containers on one machine is the actual problem being solved here; k8s solves a different problem (multi-node scheduling) this project doesn't have | Kubernetes / Helm |

## 4. Folder structure

```
ai-agent-platform/
├── docker-compose.yml
├── .env.example
├── db/init.sql                  # schema + seed data
├── api-gateway/
│   ├── app/{main,config,rate_limit}.py
│   └── tests/test_gateway.py
├── agent-service/
│   ├── app/{main,agent,intent_router,llm_planner,mcp_client,cache,db,config,models}.py
│   └── tests/{test_intent_router,test_agent_api}.py
├── mcp-tool-server/
│   ├── app/{server,db,config}.py
│   ├── app/tools/{database_tool,search_tool,metrics_tool}.py
│   └── tests/{test_database_tool,test_search_tool,test_metrics_tool}.py
├── worker/
│   └── app/{worker,tasks,db,mcp_client,config}.py
└── scripts/demo_requests.sh
```

Each service has its own `requirements.txt` and `Dockerfile` and can be
built/deployed independently — a deliberate microservices property, not
just a folder convention (see [Scope decisions](#8-scope-decisions-what-was-deliberately-left-out)).

## 5. Step-by-step implementation plan

This is the order the project was actually built and verified in:

1. **MySQL schema first** (`db/init.sql`) — decide the data shape before
   writing any tool code against it.
2. **MCP Tool Server** — implement and register the 3 tools with
   `@mcp.tool()`, run it standalone, and verify with a real MCP client
   (`ClientSession` + `streamablehttp_client`) that `list_tools()` and
   `call_tool()` work end-to-end *before* building anything on top of it.
3. **Agent Service** — rule-based router first (no external dependency
   to debug), wired to the MCP client; Redis caching added next; Claude
   tool-use planner added last as an alternate path.
4. **Worker + async report job** — RQ queue, job function, status
   polling endpoint.
5. **API Gateway** — auth and rate limiting in front of the
   already-working agent service.
6. **Docker Compose** — wire all of the above together with health
   checks so dependent services wait for MySQL/Redis to be ready.
7. **Tests** — written per service, against fakes/in-memory substitutes
   for MySQL/Redis/MCP so they run in under a second with no
   infrastructure needed.

## 6. Setup

### Prerequisites

- Docker and Docker Compose (Docker Desktop on Windows/Mac, or Docker
  Engine + the Compose plugin on Linux)
- No local Python, MySQL, or Redis installation needed — everything
  runs in containers

### Steps

1. **Clone the repository and enter it:**
   ```bash
   git clone <this-repo-url>
   cd ai-agent-platform
   ```

2. **Create your environment file from the template:**
   ```bash
   cp .env.example .env
   ```
   The defaults work out of the box — `AGENT_MODE=rule_based` needs no
   API key at all. Leave it as-is for the first run.

3. **Build and start the full stack:**
   ```bash
   docker compose up --build
   ```
   This builds four service images and starts six containers: MySQL
   (auto-seeded from `db/init.sql`), Redis, the MCP tool server, the
   agent service, an RQ worker, and the API gateway. First build takes
   a few minutes; subsequent runs are much faster thanks to Docker's
   layer cache.

4. **Wait for a clean startup.** You'll see each service log
   `Application startup complete`, and MySQL/Redis report `healthy` in
   the compose output. If anything crashes on first boot, check
   `docker compose logs <service-name>` — most first-run issues are
   either a stale port already in use or `.env` not being present yet.

5. **Verify it's up:**
   ```bash
   curl http://localhost:8000/health
   ```
   Expect `{"status":"ok"}`.

### Using it

**Dashboard (recommended):** open **http://localhost:8000** in a
browser — a full operator console with a chat interface, order/customer
lookups, an async report trigger, and live system metrics, all showing
the agent's tool-call trace as it happens.

**Demo script:**
```bash
bash scripts/demo_requests.sh
```
Walks through every scenario in [section 10](#10-demo-scenarios) in
order.

**Direct API call:**
```bash
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -H "X-API-Key: dev-local-key" \
  -d '{"query": "what is the status of order 4?"}'
```

### Running with the LLM agent mode

By default `AGENT_MODE=rule_based` and nothing needs an API key. To see
a real model pick (and chain) tools via the MCP schema instead of the
regex router, two providers are supported:

**Groq (free, no credit card)** — the practical way to actually run
this. Get a key at [console.groq.com](https://console.groq.com), then
in `.env`:

```
AGENT_MODE=llm
LLM_PROVIDER=groq
GROQ_API_KEY=gsk_...
```

**Anthropic (Claude tool-use)** — generally needs billing configured
on the account:

```
AGENT_MODE=llm
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
```

Restart the agent service after either change:
```bash
docker compose up --build agent-service
```

The `/query` response shape is identical across all three
configurations (same `steps` array) — only how those steps get decided
changes, which is the point: `agent.handle_query` doesn't need to know
which strategy produced them.

Worth knowing if you switch providers: Claude's tool-use API and the
OpenAI-compatible format Groq speaks use genuinely different wire
formats for tool calls (`tool_use`/`tool_result` content blocks vs.
`tool_calls` on the message plus `role: "tool"` replies) — `llm_planner.py`
has two separate loop implementations, not one loop with a swapped
base URL.

### Shutting down

```bash
docker compose down       # stop and remove containers, keep data
docker compose down -v    # also wipe the MySQL volume for a clean reseed
```

## 7. Running the tests

Each service's tests run independently, matching how they'd be tested in
CI for real independently-deployable services:

```bash
pip install -r requirements-dev.txt

cd mcp-tool-server && pip install -r requirements.txt && python -m pytest tests/ -v && cd ..
cd agent-service    && pip install -r requirements.txt && python -m pytest tests/ -v && cd ..
cd api-gateway      && pip install -r requirements.txt && python -m pytest tests/ -v && cd ..
```

35 tests total, all offline (no live MySQL/Redis/MCP server or API keys needed):
- `mcp-tool-server`: Database Tool logic against an in-memory SQLite
  engine, Search Tool ranking, Metrics Tool sanity checks (10 tests)
- `agent-service`: rule-based router decisions, eligibility-chain
  detection, single-tool and two-tool `/query` flows with MCP/DB/cache
  mocked out, plus the Groq tool-loop plumbing against a fake client
  (21 tests)
- `api-gateway`: auth rejection, rate-limit enforcement with fakeredis,
  successful proxying (4 tests)

## 8. Scope decisions (what was deliberately left out)

- **No Kubernetes.** Compose runs 6 containers on one host, which is the
  actual deployment target here. K8s solves multi-node scheduling and
  rolling updates across a fleet — a different problem than this project
  has.
- **No OAuth2/JWT.** A single shared API key checked at the gateway
  demonstrates the *shape* of gateway-level auth (reject before it
  reaches any service) without building a user/token system nothing
  else in the project needs.
- **No service mesh / distributed tracing stack.** With 4 custom
  services, `docker compose logs` and the `agent_query_log` MySQL table
  are enough to answer "what did the agent do and why" — the audit log
  table exists specifically to cover this without extra infrastructure.
- **Fixed-window rate limiting, not a sliding window / token bucket.**
  One Redis `INCR` per request vs. several; the boundary-burst tradeoff
  is explained in `rate_limit.py` and is acceptable at this scale.
- **New MCP client connection per tool call, not a pooled/persistent
  session.** Simpler concurrency story at this scale; named in
  `mcp_client.py` as the first thing to optimize if this went to
  production.

## 9. A bug worth knowing about (and a good interview story)

While building the MCP server, `from __future__ import annotations` was
added to `server.py` out of habit (used elsewhere in the project for
Python 3.12-style union types). It broke tool registration with:

```
TypeError: issubclass() arg 1 must be a class
```

Root cause: that import makes **all** annotations in the module
evaluate to strings (PEP 563), including the `@mcp.tool()`-decorated
functions' parameter types. FastMCP's tool registration inspects those
annotations directly (not via `typing.get_type_hints`, which would
resolve the strings back to real types), so it received the string
`"str"` where it expected the class `str`. Fix: remove the future import
from that one file. The other modules keep it since they don't define
MCP tools.

A second one, hit deploying rather than developing: MySQL 8's default
auth plugin is `caching_sha2_password`, which needs RSA key exchange —
and that needs the `cryptography` package, which isn't a hard dependency
of `pymysql` (it's optional, only required for that specific auth
method). Every tool that didn't touch MySQL (search, caching, metrics)
worked fine, which is what pointed at MySQL auth specifically rather
than something broader like container networking. Fixed by adding
`cryptography` to the three services that connect to MySQL
(`agent-service`, `mcp-tool-server`, `worker`).

## 10. Demo scenarios

See `scripts/demo_requests.sh` for a runnable version of all of these.

1. **Order status lookup** — "What is the status of order 4?" → routes
   to `db_get_order_status`, hits MySQL, returns a one-line status.
2. **Customer order history** — "show me orders for Priya Nair" → routes
   to `db_get_customer_orders`.
3. **Policy question, then a cache hit** — "what is your refund policy?"
   asked twice; the second response has `"cache_hit": true` and is
   visibly faster.
4. **System health question** — "how is the CPU and memory doing right
   now?" → routes to `system_metrics`, returns real numbers from the
   container.
5. **Multi-step chain** — "is order 4 eligible for a refund?" → calls
   `db_get_order_status` first, then `search_knowledge_base` with a
   policy query chosen based on that order's status (not the original
   question text) — look at the `steps` array in the response to see
   both calls and how the second one depends on the first.
6. **Async report** — `POST /reports` returns a `job_id` immediately;
   polling `GET /reports/{job_id}` shows `queued` → `running` → `done`
   with a sales summary as the worker finishes the job in the
   background.
7. **Rate limiting** — firing more than `RATE_LIMIT_PER_MINUTE` requests
   in a minute starts returning `429`.
8. **Auth rejection** — any request to the gateway without a valid
   `X-API-Key` gets `401` before it ever reaches the agent.

## A note on numbers

No latency/throughput numbers are claimed anywhere in this project
because none were measured under load. `latency_ms` in the `/query`
response and the `agent_query_log` table are real, per-request
measurements you can look at — if you want an actual number to put on a
resume (e.g. "p95 latency under N req/s"), run a load test (e.g. `hey`
or `locust`) against the running stack and report what it measures,
rather than estimating.
