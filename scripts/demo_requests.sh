#!/usr/bin/env bash
# Realistic demo requests against the running stack (docker compose up).
# Run from the project root: bash scripts/demo_requests.sh
set -euo pipefail

GATEWAY_URL="http://localhost:8000"
API_KEY="${GATEWAY_API_KEY:-dev-local-key}"

hr() { echo; echo "----------------------------------------"; echo "$1"; echo "----------------------------------------"; }

hr "1. Health check (no auth needed)"
curl -s "$GATEWAY_URL/health"; echo

hr "2. Missing API key -> should be rejected (401)"
curl -s -o /dev/null -w "HTTP %{http_code}\n" -X POST "$GATEWAY_URL/query" \
  -H "Content-Type: application/json" -d '{"query": "hello"}'

hr "3. Order status lookup -> routes to db_get_order_status"
curl -s -X POST "$GATEWAY_URL/query" \
  -H "Content-Type: application/json" -H "X-API-Key: $API_KEY" \
  -d '{"query": "What is the status of order 4?"}'; echo

hr "4. Customer order history -> routes to db_get_customer_orders"
curl -s -X POST "$GATEWAY_URL/query" \
  -H "Content-Type: application/json" -H "X-API-Key: $API_KEY" \
  -d '{"query": "show me orders for Priya Nair"}'; echo

hr "5. Policy question -> routes to search_knowledge_base"
curl -s -X POST "$GATEWAY_URL/query" \
  -H "Content-Type: application/json" -H "X-API-Key: $API_KEY" \
  -d '{"query": "what is your refund policy?"}'; echo

hr "6. Same policy question again -> should be a cache hit this time"
curl -s -X POST "$GATEWAY_URL/query" \
  -H "Content-Type: application/json" -H "X-API-Key: $API_KEY" \
  -d '{"query": "what is your refund policy?"}'; echo

hr "7. System health question -> routes to system_metrics"
curl -s -X POST "$GATEWAY_URL/query" \
  -H "Content-Type: application/json" -H "X-API-Key: $API_KEY" \
  -d '{"query": "how is the CPU and memory doing right now?"}'; echo

hr "8. Multi-step chain -- order status feeds a second, dependent policy search"
curl -s -X POST "$GATEWAY_URL/query" \
  -H "Content-Type: application/json" -H "X-API-Key: $API_KEY" \
  -d '{"query": "is order 4 eligible for a refund?"}'; echo
echo "(look at the \"steps\" array in the response above -- two tool calls:"
echo " db_get_order_status first, then search_knowledge_base with a query"
echo " chosen based on THAT result, not the original user text.)"

hr "9. Kick off an async sales report job"
JOB_JSON=$(curl -s -X POST "$GATEWAY_URL/reports" \
  -H "Content-Type: application/json" -H "X-API-Key: $API_KEY" \
  -d '{"report_type": "sales_summary"}')
echo "$JOB_JSON"
JOB_ID=$(echo "$JOB_JSON" | python3 -c "import sys, json; print(json.load(sys.stdin)['job_id'])")

hr "10. Poll the job until it's done"
for i in 1 2 3 4 5; do
  STATUS_JSON=$(curl -s "$GATEWAY_URL/reports/$JOB_ID" -H "X-API-Key: $API_KEY")
  echo "poll $i: $STATUS_JSON"
  STATUS=$(echo "$STATUS_JSON" | python3 -c "import sys, json; print(json.load(sys.stdin)['status'])")
  if [ "$STATUS" = "done" ] || [ "$STATUS" = "failed" ]; then
    break
  fi
  sleep 1
done

hr "11. Rate limit test -- fire requests past the per-minute limit"
for i in $(seq 1 35); do
  CODE=$(curl -s -o /dev/null -w "%{http_code}" -X POST "$GATEWAY_URL/query" \
    -H "Content-Type: application/json" -H "X-API-Key: $API_KEY" \
    -d '{"query": "system metrics please"}')
  echo -n "$CODE "
done
echo
