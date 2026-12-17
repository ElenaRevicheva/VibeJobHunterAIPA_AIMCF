#!/usr/bin/env bash
# The eval harness, on a schedule (Elena, 17 Dec 2026: "it should run automatically").
#
#   daily   the free layers: every test in evals/ that runs without an AI provider
#           (gate, scoring, routing, golden set, alerts, memory, sources).
#   weekly  the live layers, which call real AI providers and cost a few cents a run:
#           Layer 4 (test_llm_judge.py: are the judge's verdicts right?) and
#           Layer 5 (test_provider_chain.py: does every provider behind the judge
#           still return a usable verdict?).
#
# Silent on PASS (the log keeps a RESULT line). One Telegram message on FAIL, naming
# the failing tests, so a broken rule or a dead provider is seen the same day.
#
# Known stale test, left out on purpose: evals/test_provider_bypass.py::
# test_dead_claude_is_called_once_then_skipped expects a Claude call that the free
# model tier now skips by design (NOW.md, 1 Nov 2026). It would alarm every day.
#
# .env is read with grep/cut, never sourced (see job-board-watch.sh for why).

set -uo pipefail
cd /home/ubuntu/VibeJobHunterAIPA_AIMCF || exit 2
MODE="${1:-daily}"

_env() { grep -E "^${1}=" .env 2>/dev/null | head -1 | cut -d= -f2- | tr -d "\"'" ; }

STALE="evals/test_provider_bypass.py::test_dead_claude_is_called_once_then_skipped"
if [ "$MODE" = "weekly" ]; then
  ARGS=(evals/test_llm_judge.py evals/test_provider_chain.py)
else
  ARGS=(evals/ --ignore=evals/test_llm_judge.py --ignore=evals/test_provider_chain.py --deselect "$STALE")
fi

echo "=== eval harness ($MODE) $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
OUT=$(timeout 1800 ./venv/bin/python -m pytest "${ARGS[@]}" -q -p no:cacheprovider -rfEs -W ignore 2>&1)
rc=$?
SUMMARY=$(printf '%s\n' "$OUT" | grep -E '^=+ .*(passed|failed|error|skipped|no tests ran).* =+$' | tail -1 | tr -d '=' | sed 's/^ *//')
FAILED=$(printf '%s\n' "$OUT" | grep -E '^(FAILED|ERROR) evals/' | cut -c1-160 | head -8)
SKIPS=$(printf '%s\n' "$OUT" | grep -E '^SKIPPED \[' | cut -c1-160 | head -5)
printf '%s\n' "${FAILED}" "${SKIPS}" | sed '/^$/d'

if [ $rc -eq 0 ]; then
  echo "RESULT: PASS ($MODE) — ${SUMMARY:-no summary}"
  exit 0
fi

echo "RESULT: FAIL ($MODE, rc=$rc) — ${SUMMARY:-no summary}"
TELEGRAM_BOT_TOKEN=$(_env TELEGRAM_BOT_TOKEN)
TELEGRAM_CHAT_ID=$(_env TELEGRAM_CHAT_ID)
if [ -n "$TELEGRAM_BOT_TOKEN" ] && [ -n "$TELEGRAM_CHAT_ID" ]; then
  MSG="🧪 VJH eval harness ($MODE) FAILED: ${SUMMARY:-rc=$rc}
${FAILED:-see ~/logs/eval-harness.log}"
  code=$(curl -s -o /dev/null -w '%{http_code}' "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
    --data-urlencode "chat_id=${TELEGRAM_CHAT_ID}" --data-urlencode "text=${MSG}")
  echo "telegram: HTTP $code"
fi
exit $rc
