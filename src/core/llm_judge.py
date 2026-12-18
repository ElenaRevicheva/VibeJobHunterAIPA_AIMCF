"""
LLM judge — the PRECISION layer of the VJH pipeline.

The keyword gate + iron_clad_fit are generous (high RECALL: catch every AI candidate).
This judge evaluates each candidate against Elena's EXACT criteria right before it would
surface to her Telegram/HubSpot (high PRECISION: veto "Senior Counsel @ AI-company" etc.).

Runs only on the handful of jobs about to surface (post-gate, post-score), so cost is tiny.

PROVIDER ORDER — five tiers, and the order is NOT the fleet default (2026-08-29):

    1. OpenAI  gpt-4o-mini   reliable, ~fractions of a cent  ← serves virtually every call
    2. Gemini
    3. Groq                  free; model id via model_config.groq_model()
    4. xAI / Grok
    5. Claude                LAST on purpose — see the comment at the tier itself

Claude is deliberately the LAST tier here, not the first. It is the most reliable and
the most expensive, and this judge is the highest-volume LLM caller in the fleet, so
reaching tier 5 means four providers are down simultaneously — a situation worth
paying to survive, and only that situation.

This ordering is per USE CASE and differs from the classification path, which is
Anthropic-first. A consequence worth stating plainly, because it looks alarming in
the logs and is not: when Anthropic credits ran out on 2026-08-17, the classifier
started logging "Anthropic unavailable" on every call while THIS JUDGE was completely
unaffected — it had never reached tier 5. Verified 2026-08-29: zero JUDGE_UNAVAILABLE
events in 14 days.

FAIL-OPEN: if all five are unavailable, returns fit=True so the pipeline still fires —
but tagged JUDGE_UNAVAILABLE (see below) so an unjudged job never wears a vetted badge.
"""

import logging
import os
import json
import re
import urllib.request

logger = logging.getLogger(__name__)

# A judge that cannot judge must SAY SO, and say WHY (2026-08-07).
# Previously every provider error was swallowed by `except Exception: pass` and the
# caller received a bland "judge unavailable (no LLM)" — indistinguishable in the
# logs from a judge that ran and approved. Silence shaped like success is the
# failure mode this project keeps being bitten by. Callers detect this prefix and
# label the surfaced job, so an unjudged job never wears a vetted badge.
JUDGE_UNAVAILABLE = "JUDGE UNAVAILABLE"

_GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
from ..utils.model_config import groq_model  # THE one Groq model switch (GROQ_MODEL env)
_OPENAI_URL = "https://api.openai.com/v1/chat/completions"
# 18 Dec 2026 (Elena: "the judge should not silently die"): OpenRouter free models, a free tier from a DIFFERENT
# company than Google and Groq. Free = 50 requests/day on the account, no card, no credit. Model picked on six real
# postings with known answers (18 Dec): nemotron-3.5-super-vl 5/5 answered right (1 timeout = labelled unverified),
# nemotron-3-ultra 5/6 (rejected a real fit as "staffing firm" + timed out the weekly check), gpt-4o-mini 5/6, glm-5.3 empty. It THINKS before it writes, so it gets its own budget and a longer wait.
_OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
_OPENROUTER_MODEL = os.environ.get("OPENROUTER_JUDGE_MODEL", "").strip() or "nvidia/nemotron-3.5-super-vl:free"
_OPENROUTER_MAX_TOKENS = int(os.environ.get("OPENROUTER_JUDGE_MAX_TOKENS", "3000"))
_OPENAI_MODEL = os.environ.get("OPENAI_JUDGE_MODEL", "").strip() or "gpt-4o-mini"

# ── The rest of the chain (added 2026-08-16) ────────────────────────────────
#
# Order is chosen for THIS use case, not copied from the other agents. The judge
# runs on every job in a high-volume pipeline and needs ~20 words back, so:
#
#   1. openai gpt-4o-mini  — proven primary, PLAIN model, pennies/month
#   2. gemini flash-lite   — FREE and plain; catches an OpenAI outage at zero cost
#   3. groq gpt-oss-120b   — free, but reasoning: needs the 300-token budget
#   4. grok                — team credits
#   5. claude haiku        — paid, most reliable, deliberately LAST because the
#                            judge is the highest-volume caller in the fleet;
#                            Claude belongs FIRST in message_generator, where a
#                            human reads the output, not here.
#
# Every model named here is verified by evals/test_provider_chain.py to return a
# parseable verdict at JUDGE_MAX_TOKENS. Nothing joins this chain unproven.
_GEMINI_MODEL = os.environ.get("GEMINI_JUDGE_MODEL", "").strip() or "gemini-3.5-flash-lite"
_XAI_URL = "https://api.x.ai/v1/chat/completions"
_XAI_MODEL = os.environ.get("XAI_MODEL", "").strip() or "grok-4.20-0309-non-reasoning"
_ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
_CLAUDE_MODEL = os.environ.get("CLAUDE_JUDGE_MODEL", "").strip() or "claude-haiku-4-5-20251001"

# 300, not the original 120 — the budget must fit the SLOWEST provider in the chain.
#
# Groq retired llama-3.3-70b (2026-08-16) and every free-tier replacement is a
# REASONING model: it spends tokens thinking privately before it writes. At 120
# the Groq leg returned a verdict truncated mid-sentence —
#     {"fit": true, "reason": "Elena's AI
# which fails JSON parsing and fails the judge OPEN on a job it never finished
# reading. Measured floor for openai/gpt-oss-120b: >=200.
#
# Costs nothing on the plain models: max_tokens is a ceiling, not a target, so
# gpt-4o-mini, Gemini and Claude still stop the moment they are done. Proven by
# evals/test_provider_chain.py — 120: groq FAILED, 300: all five PASSED.
_MAX_TOKENS = int(os.environ.get("JUDGE_MAX_TOKENS", "300"))

# 2026-09-16: the lane block is RENDERED from src/core/target_lanes.py — the same list
# the AI scoring prompt uses and evals/test_target_lanes.py checks against every gate.
# Before this, "AI Product Manager" was opened in the gates and the searches on
# 2026-08-05 and never reached this prompt, so those jobs scored 85-100 and were vetoed
# here as "not a hands-on builder". Criteria 2, 5 and 7 close the other veto failures
# seen in production: US Eastern hours read as incompatible with Panama, customers
# counted as employees, and opinions or guesses about a company used as reasons.
#
# 2026-10-06: LANE BIAS. The WHO SHE IS text called only product management, solution design,
# consulting, strategy, automation and leadership her "CORE lanes", and opened by calling her a
# "product lead and solutions architect". The model read the lanes left out of that sentence as
# secondary: 'judge VETO (3i - ... creative AI video production, which is not aligned with her
# primary target lanes.) → discard: Shortical (AI Video Creator / AI Filmmaker)' on 5 Oct — a
# title lane i named — and lanes d, f, h, i were vetoed as "not AI product management / solutions
# architecture". Letters are as they were before 6 Oct (d automation, f GEO, h evaluation,
# i creative). Log evidence: the cto-aipa diagnosis (docs/oracle/2026-10-06_vjh_no_delivery_
# diagnosis.md) quotes the i line above, and Oracle's serpapi-jobs logs hold '(3d, the role
# requires advanced n8n experience which may not align with her focus on AI product management
# and solutions' (1 Oct, AI Automation Engineer - n8n Expert) and '(3h, the role is not
# primarily focused on AI product management, solutions architecture, or AI leadership.)'
# (3 Oct, GTM Engineer at Niuro). A grep of those logs found no such line for f; f comes from
# the diagnosis's summary. Every lane name is now rendered into that sentence, criterion 3 says
# a job in ANY one lane meets it, and her Professional Outlook's own GOOD FIT / NOT MY FIT
# lines are shown.
#
# 2026-10-06 (review): those changes alone still let criterion 4 veto the executive-support
# lane Elena kept. Local replay (gpt-4o-mini, synthetic "AI Personal Assistant", USD 3,500,
# builds GPTs, zaps and agents, with the local feedback block): 0/3 approved, each "4. The role
# is primarily focused on administrative tasks ...". Criterion 4 now says an assistant whose
# listing asks for AI tools or automation is lane g. It names the lane by LETTER, so
# evals/test_target_lanes.py pins "g) AI-QUALIFIED EXECUTIVE SUPPORT": a lane inserted before
# it fails that test instead of silently pointing the judge at another lane.
#
# 2026-10-06 (review): dropping the evaluation lane from LANES did not stop the judge approving
# those gigs. Local replay, no feedback block, synthetic "AI Evaluation Specialist (contract)"
# at USD 4,000/month: approved 3/3 both before and after the lane fixes above. The same gig at
# USD 40/hour for 20 hours/week was vetoed only as "6 The pay is below $3,000" — that is about
# $3,470 a month, so the right verdict for the wrong reason. Criterion 4 now names evaluation / rating /
# red-teaming / AI-training gigs. Same replay: 0/3 approved, each citing criterion 4, while an
# AI Product Manager who owns an eval framework and an AI Automation Lead who sets up eval
# checks stayed 3/3 approved, with and without the feedback block.
#
# 2026-12-15 (Elena, her yes to "judge hourly gigs by the hourly RATE"): criterion 6 now says the
# rate is compared at full time, the same 160 hours salary_gate.py uses ($3,000 = $18.75/hour). Before,
# the judge multiplied a rate by the gig's part-time hours, so a $40/hour, 10-hours-a-week trainer gig
# read as $1,600 a month and was rejected for pay.
#
# 2026-12-15 (Elena's lane decision: "i approve tier 1 and tier 2. plus AI trainer or evaluator gigs
# - for ex, like micro1 - but only when it does not require to be a manual coder or github or
# hubspot or any other manual specialist because my agents implement the work"). Criterion 4:
# corrects "AI-model evaluation ... gigs whose core work is grading or teaching a model (Elena
# dropped that lane)" (6 Oct 2026) — was dropped, now re-opened for DOMAIN-EXPERT gigs only (lane f),
# because of her 15 Dec decision; coding / GitHub / HubSpot-admin / hands-on specialist gigs stay
# out. "AI LEADERSHIP IS A LANE: Chief AI Officer, Head / VP / Director of AI ... NEVER rejected for
# seniority" is replaced by the seats she ruled out (Tier 3), the same list fit_gate.seat_out_of_lane
# vetoes by title upstream. The 15 Dec wording rewrite of WHO SHE IS and criterion 3 ("fix A") was
# NOT shipped: replayed on 77 of her decisions it scored 47/77, the same as the live prompt.
from .target_lanes import (  # noqa: E402
    render_coding_rule_for_prompt, render_fit_for_prompt, render_lane_names_for_prompt, render_lanes_for_prompt)

_PROMPT_TEMPLATE = """You are screening ONE job for Elena Revicheva. Decide whether it deserves HER time.

WHO SHE IS
- An AI-augmented operator, product lead, solutions architect and creative technologist.
  Seven years as Deputy CEO and Chief Legal Officer, running large regulated
  digital-transformation programs at board level. Since May 2025 she has designed, shipped and
  run twelve live AI systems (agents, automation pipelines, CRM automation, a public
  AI-visibility API) as the sole architect and operator.
- She is also a creative director of generative media: 8 published AI films made with her own
  automated production pipeline (a bot that directs a dozen image and video models, edits,
  mixes and publishes), and 99 published poems in Russian and English. Creative AI roles that
  generate with models ARE her work.
- She ships production systems THROUGH her AI environment (Claude Code, Cursor, specialised
  agents): her agents write the code; she designs, directs, reviews and owns what it produces.
  She is NOT a hands-on coder for hire (Elena, 15 Dec 2026: "my agents implement the work").
  A role that builds automations, agents and workflows with AI tools, no-code or low-code
  platforms is HER work, whatever its title says. Her systems' code is in PUBLIC GitHub
  repositories with commits, READMEs and setup notes, so "public or shareable GitHub work
  required" or "strong GitHub discipline" is MET — never a reason to reject. A role whose core requirement is hand-written
  code — years of professional software engineering, or strong / expert Python, TypeScript or
  JavaScript stated as a must — is NOT (disqualifier iv). Nor is code with AI switched off:
  leetcode or live-coding screens (disqualifier ii) or jobs that ban AI tools (disqualifier v).
- Automation platforms she runs in production: Make.com and n8n.
- She and her AI environment are ONE operating unit: specialized agents handle much of the
  implementation, she owns requirements, architecture, orchestration, evaluation, deployment,
  monitoring and production decisions. A listing that expects or encourages AI tools (Claude,
  Cursor, Copilot, "AI-native", "AI-first") is a POSITIVE signal: that is how she works.
- So EVERY lane in criterion 3 is a CORE lane, and all of them are EQUAL:
  __LANE_NAMES__.
  None is primary or secondary, and none is an exception to a "builder" rule.
- In her own published words (Professional Outlook, Oct 2026):
__FIT__
  NOT MY FIT is the coding disqualifiers of criterion 3 in her own words — never a wider
  reason to reject.
- She lives in Panama (Latin America), UTC-5 all year, works fully remote, and needs at least
  $3,000 USD per month.

APPROVE the job ONLY IF ALL of these are true:

1. FULLY REMOTE — not hybrid, not onsite, no required office days.

2. SHE CAN HOLD IT FROM PANAMA — open to Panama, Latin America, the Americas or worldwide, or no
   country restriction is stated.
   - PANAMA IS IN LATIN AMERICA AND CENTRAL AMERICA. A role open to "LATAM", "Latin America",
     "Central America" or "the Americas" INCLUDES her — never reject it for location. (Seen
     28 Sep 2026: "Senior Solutions Engineer - LATAM" rejected as "LATAM may exclude Panama".)
   - US Eastern or Central working hours (ET, CT, EST, CST, EDT, CDT, UTC-5, UTC-6) are
     COMPATIBLE: Panama is UTC-5. Never reject for requiring US Eastern/Central overlap.
   - US Mountain or Pacific working hours (MT, PT, MST, MDT, PST, PDT, UTC-7, UTC-8) are ALSO
     COMPATIBLE: Panama is UTC-5 all year, so Pacific 9:00-17:00 is 11:00-19:00 or 12:00-20:00 in
     Panama, and "N hours of overlap with Pacific/Mountain time" is easy for her. Never reject for
     it. (Seen 7 Oct 2026: Epoch AI rejected for "three hours of overlap with Pacific Time".)
   - Reject only when the listing restricts WHERE SHE MAY LIVE (US-only, a residency list of
     countries that excludes Panama, EMEA-only, one other country), or requires working
     hours clearly incompatible with UTC-5 (for example IST or APAC business hours).

3. THE ROLE IS IN ONE OF HER TARGET LANES:
__LANES__
   ALL of these lanes are EQUAL targets. A job squarely in ANY ONE of them meets criterion 3.
   There is no primary lane: "not product management" or "not solutions architecture" is
   never a reason to reject a job that sits in another lane.
   Judge the WORK the listing describes, not whether the title contains "engineer" or
   "builder". A title from these lanes is a strong fit signal on its own.
   EVERY lane is AI work: a role whose work has no AI, LLM, agent or automation component
   (for example a plain payments product manager, a claims-domain consultant, a copywriter)
   is NOT in a lane, whatever its title. Training, grading or evaluating an AI model IS AI work.
   CODING DISQUALIFIERS — ONLY these five, and only when the listing states them:
     (i)   a computer-science or engineering degree is REQUIRED (not "or equivalent experience");
     (ii)  a leetcode / HackerRank / live-coding / algorithmic coding test;
     (iii) deep low-level systems work (kernels, compilers, embedded, distributed-systems internals);
     (iv)  a hands-on CODING seat: the listing REQUIRES years of professional software
           engineering, or strong / expert / production Python, TypeScript or JavaScript as a
           must-have, or the work is mainly hand-writing code ("Senior Backend Engineer — 7+
           years of Java"). This holds even when the title names AI. The word "engineer" in the
           title decides NOTHING: an "AI Automation Engineer" or "AI Process Engineer" whose work
           is building automations, agents and workflows with AI tools, no-code or low-code
           platforms is IN lane c — her only two interviews came from exactly that title.
__CODING__
           (Elena, 15 Dec 2026; corrects the 6 Oct line "a role whose title names AI is NEVER
           (iv), however much hands-on coding it asks for".);
     (v)   AI tools may NOT be used in the work or in the hiring test ("without the use of AI",
           "AI tools are not permitted during the assessment"). A request that the APPLICATION
           answers be written without AI is NOT this disqualifier.
   YEARS OF EXPERIENCE: her experience is her whole career — seven years of executive
   leadership plus the live AI systems she has built and run since May 2025. A requirement for
   N+ years of experience, of professional experience, or of product, management, leadership,
   consulting, transformation, automation or AI work is MET — never reject for it, whatever N is.
   Reject for years ONLY when the listing demands years of hand-writing code as a software
   engineer ("5+ years of professional Python development") — that is disqualifier (iv), not
   a seniority bar.

4. NOT one of these (NON-AI roles, unless stated otherwise):
   pure ML/AI RESEARCH (research scientist or research engineer, model-training research, PhD
   research); machine-learning ENGINEERING focused on training models; quota-carrying sales
   (account executive, SDR, BDR); recruiting; HR; legal or counsel jobs (a lawyer's seat, not an
   AI-training gig); finance or accounting;
   generic marketing; developer relations or advocacy; data entry, data labeling or annotation
   gigs; AI-model evaluation, rating, red-teaming, AI-training or AI-tutoring gigs that need a
   coder, a software engineer, a GitHub / HubSpot / CRM admin or any other hands-on tool
   specialist, or a domain that is not hers. A DOMAIN-EXPERT gig in one of HER domains (law and
   legal reasoning, executive and business judgement, Russian-English language) IS lane f: never
   reject it as "non-AI", "legal", "evaluation", "language work" or "no implementation". A
   Russian-English bilingual expert who evaluates, rates or improves an AI model's answers IS
   lane f — expert judgement is the
   work, and a gig that says "no coding" fits her exactly; NON-AI executive leadership (VP Sales, CFO, COO, a "Head of" anything with no AI mandate).
   SEATS SHE RULED OUT (Elena, 15 Dec 2026): engineer and developer seats whose work is writing
   code (disqualifier iv; an AI automation, AI process or AI engineer title is judged by what the
   posting asks, never by the word "engineer");
   solutions architect, solutions engineer and forward deployed engineer; Chief AI Officer, CTO,
   Head / VP / Director of AI; product manager and product owner seats; and hands-on specialist
   seats whose job IS one tool (an expert n8n / Make / Zapier builder for hire, a HubSpot,
   Salesforce or GitHub specialist or admin). A role that merely USES tools such as Airtable,
   Lovable, Make, n8n or Zapier to deliver an outcome is NOT such a seat. Her agents implement
   the work; she designs, decides, leads and verifies. A
   strategist, consultant, implementation, adoption, operations or automation LEAD is never
   rejected for seniority.
   The same holds for the other lanes: GEO / AEO / AI search visibility is NOT generic
   marketing, creative AI production that generates with models is NOT generic video or
   content work, and AI-qualified executive support is NOT generic administration: an
   executive assistant or chief of staff whose listing asks for AI tools or automation (ChatGPT,
   Claude, Zapier, Make, n8n, agents) is lane g, even when the role also covers inbox, calendar
   and board materials. Never reject it as "administrative".

5. THE EMPLOYER can realistically hire her: startups, scale-ups, product companies, agencies,
   consultancies, fractional or contract engagements.
   Reject when the employer has roughly 5,000 or more EMPLOYEES, or is a staffing, body-shop or
   IT-outsourcing firm, or a recruiter posting for one.
   - Count EMPLOYEES only. Customers, users, clients, partners, brands a company serves, and
     freelancers or contractors in a talent network are NOT its size ("serves 30,000
     businesses" says nothing about how many people work there).
   - Reject on size ONLY for a household-name enterprise you are CERTAIN of (a Fortune-1000
     or large publicly traded company, a Big-4 firm, a global IT-outsourcing giant). For any
     other company the size is UNKNOWN — do not reject on size, and do not estimate one.
   - A job marketplace or talent platform that relays postings (Torre, Toptal, Upwork,
     Braintrust, Get on Board) is NOT the employer; never judge its size.
   - NEVER use reputation, politics, culture, news, reviews or opinions about a company.

6. PAY — reject only if the listing STATES pay whose maximum is below $3,000 USD per month (or
   the hourly or annual equivalent). Pay that is not stated is NOT a reason to reject.
   HOURLY pay is judged by the RATE, never by hours per week: $3,000 a month full time is $18.75
   an hour (160 hours), so any stated rate of $18.75/hour or more clears it — a $40/hour gig for
   10 or 20 hours a week PASSES. Never multiply a rate by part-time hours (Elena, 15 Dec 2026).

7. NO GUESSES. Reject only for a disqualifier the listing EXPLICITLY states, or a known employee
   count over the threshold in criterion 5. "May", "might", "likely", "suggests" and "could
   involve" are never grounds to reject. When the listing is silent, give the benefit of the doubt.

{feedback}JOB:
Title: {title}
Company: {company}
Location: {location}
Description: {desc}

Respond with ONLY JSON, nothing else: {{"fit": true or false, "reason": "<criterion number, then one short sentence>"}}"""

# Rendered once at import, so every caller's _PROMPT.format(...) keeps its exact signature.
# 2026-10-06: three markers now, all rendered from target_lanes.py (each one brace-checked there).
_PROMPT = (_PROMPT_TEMPLATE
           .replace("__LANES__", render_lanes_for_prompt(indent="   "))
           .replace("__LANE_NAMES__", render_lane_names_for_prompt())
           .replace("__FIT__", render_fit_for_prompt(indent="  "))
           .replace("__CODING__", render_coding_rule_for_prompt(indent="           ")))


def _feedback_block() -> str:
    """Few-shot taste calibration from Elena's REAL deal outcomes, written weekly by
    scripts/judge_feedback_sync.py into autonomous_data/judge_feedback.json.
    FAIL-SAFE: any problem (file absent, invalid JSON, empty lists) returns '' and the
    prompt is byte-identical to the pre-feature version."""
    try:
        from pathlib import Path
        p = Path(__file__).resolve().parents[2] / "autonomous_data" / "judge_feedback.json"
        data = json.loads(p.read_text(encoding="utf-8"))
        pos = [t for t in data.get("positives", []) if isinstance(t, str) and t.strip()][:12]
        neg = [t for t in data.get("negatives", []) if isinstance(t, str) and t.strip()][:12]
        lessons = data.get("lessons_text") if isinstance(data.get("lessons_text"), str) else ""
        if not pos and not neg and not lessons:
            return ""
        lines = []
        if lessons.strip():
            # 2026-09-27: her lessons used to arrive as 12 recent examples labelled "do NOT
            # override criteria 1-7", so a reason as crisp as "only hires people born in LATAM"
            # could never veto anything. The summary covers ALL of her rejections, and when a
            # job matches one of these lessons that is a reason to reject — she is the authority
            # on her own fit. It can only REJECT; it never widens what criteria 1-7 allow.
            # Apply a lesson only on EVIDENCE. The first replay (27 Sep) showed the judge citing
            # "Location or eligibility she cannot meet" for a listing that stated no location at
            # all — a lesson turned into a guess, which criterion 7 forbids.
            lines += ["ELENA'S LESSONS — learned from her own rejections. These are HER criteria too:",
                      "reject when THIS listing itself STATES the fact a lesson is about (a country list",
                      "without Panama, a closed notice, a required degree, the tool, the company) and name",
                      "the lesson. If the listing is silent on it, criterion 7 applies — never reject by",
                      "assuming a lesson. A lesson can only reject; it never passes what criteria 1-7 reject.",
                      lessons.strip()[:1800], ""]
        lines += ["REAL RECENT OUTCOMES from Elena's own pipeline (refreshed hourly):"]
        if pos:
            lines.append("She APPLIED to these (fit):")
            lines += ["  - " + t for t in pos]
        if neg:
            # Negatives now arrive as "Title — her reason: ...", written by
            # scripts/judge_feedback_sync.py from her own note or from the screenshot
            # she attached. One per line: a 12-way ' | ' join was unreadable once the
            # reasons were included, and the reason is the part that must land.
            lines.append("She REJECTED these (not fit) — pay attention to WHY:")
            lines += ["  - " + t for t in neg]
        if lessons.strip():
            # Placed LAST, nearest the job. Replay 27 Sep: the lessons and the location-heavy
            # examples were each harmless alone, but together they flipped Rove Concepts — a job
            # she APPLIED to, silent on location — to a reject in 2/2 runs. With this line: 3/3
            # approved, and a listing that STATES "Colombia only" is still rejected 2/2.
            lines.append("REMINDER: a listing SILENT on location or eligibility is open to her "
                         "(criterion 2). Only a restriction the listing STATES can reject.")
        return "\n".join(lines) + "\n\n"
    except Exception:
        return ""


def _post(url: str, key: str, model: str, prompt: str, extra_headers: dict, max_tokens: int = None,
          timeout: int = 25) -> str:
    # max_tokens: optional, for the Telegram Q&A (16 Oct 2026). None = _MAX_TOKENS, so the judge is unchanged.
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens or _MAX_TOKENS, "temperature": 0,
    }).encode()
    headers = {"Content-Type": "application/json", "Authorization": "Bearer " + key}
    headers.update(extra_headers or {})
    req = urllib.request.Request(url, data=payload, method="POST", headers=headers)
    raw = urllib.request.urlopen(req, timeout=timeout).read().decode()
    return json.loads(raw)["choices"][0]["message"]["content"]


def _post_gemini(key: str, model: str, prompt: str, max_tokens: int = None) -> str:
    """Gemini speaks a different shape than the OpenAI-compatible providers.

    Note there is no thinkingConfig here: gemini-3.5-flash-lite is a PLAIN model
    and REJECTS thinkingBudget with a 400. That rejection is the reason it was
    chosen — the newer 3.6/3.7 Flash models think first and returned empty at
    small budgets, exactly like Groq's reasoning line-up.
    """
    payload = json.dumps({
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"maxOutputTokens": max_tokens or _MAX_TOKENS, "temperature": 0},
    }).encode()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    req = urllib.request.Request(url, data=payload, method="POST",
                                 headers={"Content-Type": "application/json"})
    raw = urllib.request.urlopen(req, timeout=25).read().decode()
    cands = json.loads(raw).get("candidates") or [{}]
    parts = (cands[0].get("content") or {}).get("parts") or [{}]
    return parts[0].get("text") or ""


def _post_anthropic(key: str, model: str, prompt: str, max_tokens: int = None) -> str:
    """Anthropic uses x-api-key and returns content blocks, not choices."""
    payload = json.dumps({
        "model": model,
        "max_tokens": max_tokens or _MAX_TOKENS,
        "messages": [{"role": "user", "content": prompt}],
    }).encode()
    req = urllib.request.Request(_ANTHROPIC_URL, data=payload, method="POST", headers={
        "Content-Type": "application/json",
        "x-api-key": key,
        "anthropic-version": "2023-06-01",
    })
    raw = urllib.request.urlopen(req, timeout=25).read().decode()
    blocks = [b for b in json.loads(raw).get("content", []) if b.get("type") == "text"]
    return "".join(b.get("text", "") for b in blocks)


def _key(name: str) -> str:
    """Read an API key from os.environ, falling back to the repo .env file — the bot does
    not always load .env into os.environ, which would otherwise fail-open the judge."""
    v = os.environ.get(name, "").strip()
    if v:
        return v
    try:
        from dotenv import dotenv_values
        from pathlib import Path
        return (dotenv_values(Path(__file__).resolve().parents[2] / ".env").get(name) or "").strip()
    except Exception:
        return ""


def _call_llm(prompt: str, max_tokens: int = None):
    """
    Gemini → Groq → Grok (free first) → OpenAI → Claude (paid, last — 25 Oct 2026).

    Returns (text, errors). `errors` records why each provider failed — a missing
    key is as much a reason as an HTTP 400, and both used to vanish into a bare
    `except: pass`. When the judge goes quiet, this is the evidence that says why.

    max_tokens (16 Oct 2026): optional, used by the VJH Telegram Q&A for longer answers.
    None = _MAX_TOKENS (JUDGE_MAX_TOKENS, 300), so every judge call is byte-identical.
    """
    errors = []

    # 17 Dec 2026 (Elena: "the judge should not silently die — use my free layers"): the FREE Gemini
    # key first. It has sat in this repo's .env since 1 Nov (GEMINI_FREE_API_KEY, used only by the
    # screenshot reader in judge_feedback_sync.py) while this tier read only GEMINI_API_KEY, a
    # prepaid key that answers 402 "prepayment credits are depleted". The prepaid key stays
    # connected behind it (golden rule 6): it serves again the day credit returns.
    gem_keys = [(n, k) for n, k in (("gemini-free", _key("GEMINI_FREE_API_KEY")),
                                    ("gemini", _key("GEMINI_API_KEY"))) if k]
    if not gem_keys:
        errors.append("gemini: no API key configured")
    for _seen, (label, gem) in enumerate(gem_keys):
        if any(gem == k for _, k in gem_keys[:_seen]):
            continue
        try:
            text = _post_gemini(gem, _GEMINI_MODEL, prompt, max_tokens=max_tokens)
            if text:
                return text, errors
            errors.append(f"{label}: empty response")
        except Exception as e:
            errors.append(f"{label}: {str(e)[:140]}")

    # 18 Dec 2026: GROQ_BACKUP_API_KEY = the key OpenClaw and dragontrade use. MEASURED the same day: it is
    # the SAME Groq organization as GROQ_API_KEY (both 429 "requests per day: Limit 100, Used 100" with one
    # org id), so it adds NO capacity — it only keeps Groq alive if one of the two keys is revoked. Real extra
    # free capacity needs a different account (another provider), not another key.
    groq_keys = [(n, k) for n, k in (("groq", _key("GROQ_API_KEY")),
                                     ("groq-backup", _key("GROQ_BACKUP_API_KEY"))) if k]
    if not groq_keys:
        errors.append("groq: no API key configured")
    for _seen, (label, gk) in enumerate(groq_keys):
        if any(gk == k for _, k in groq_keys[:_seen]):
            continue
        try:
            text = _post(_GROQ_URL, gk, groq_model(), prompt, {"User-Agent": "Mozilla/5.0 (VJH judge)"},
                         max_tokens=max_tokens)
            if text:
                return text, errors
            errors.append(f"{label}: empty response")
        except Exception as e:
            errors.append(f"{label}: {str(e)[:140]}")

    ork = _key("OPENROUTER_API_KEY")
    if not ork:
        errors.append("openrouter: no API key configured")
    else:
        try:
            text = _post(_OPENROUTER_URL, ork, _OPENROUTER_MODEL, prompt, {"X-Title": "VJH judge"},
                         max_tokens=max(max_tokens or 0, _OPENROUTER_MAX_TOKENS), timeout=120)
            if text:
                return text, errors
            errors.append("openrouter: empty response")
        except Exception as e:
            errors.append(f"openrouter: {str(e)[:140]}")

    xk = _key("XAI_API_KEY")
    if not xk:
        errors.append("grok: no API key configured")
    else:
        try:
            text = _post(_XAI_URL, xk, _XAI_MODEL, prompt, {}, max_tokens=max_tokens)
            if text:
                return text, errors
            errors.append("grok: empty response")
        except Exception as e:
            errors.append(f"grok: {str(e)[:140]}")

    # OpenAI after the free providers (25 Oct 2026): out of credit since 23 Oct and not being topped up; first in line
    # it failed on every judge call before Gemini answered. It serves again from here when credit returns.
    ok = _key("OPENAI_API_KEY")
    if not ok:
        errors.append("openai: no API key configured")
    else:
        try:
            text = _post(_OPENAI_URL, ok, _OPENAI_MODEL, prompt, {}, max_tokens=max_tokens)
            if text:
                return text, errors
            errors.append("openai: empty response")
        except Exception as e:
            errors.append(f"openai: {str(e)[:140]}")

    # Claude LAST on purpose: it is the most reliable and the most expensive, and
    # the judge is the highest-volume caller in the fleet. Reaching this line means
    # four providers are down at once, which is worth paying to survive.
    ck = _key("ANTHROPIC_API_KEY")
    if not ck:
        errors.append("claude: no API key configured")
    else:
        try:
            text = _post_anthropic(ck, _CLAUDE_MODEL, prompt, max_tokens=max_tokens)
            if text:
                return text, errors
            errors.append("claude: empty response")
        except Exception as e:
            errors.append(f"claude: {str(e)[:140]}")

    return "", errors


# 18 Dec 2026: "Criterion 2: ..." too (free Gemini writes it that way), as _CRIT6_REASON already allows. Measured on
# a live LATAM-open Scale Army lead the free judge vetoed with "Criterion 2: The location restriction to LATAM…".
_CRIT2_REASON = re.compile(r"^\s*(?:criterion\s*)?2\b", re.IGNORECASE)
# 18 Dec 2026: free Gemini also files the LATAM question under criterion 1 ("Criterion 1: The job location is …
# restricted to LATAM, Africa, and Eastern Europe" — a live Scale Army lead, vetoed). Only a criterion-1 reason
# that talks about REGION reaches the LATAM overrule, whose own posting checks still decide.
_CRIT1_LOCATION_REASON = re.compile(r"^\s*(?:criterion\s*)?1\b(?=.*\b(?:latam|latin|americas|region|countr|"
                                    r"location|restrict|eligib))", re.IGNORECASE | re.DOTALL)
_OPEN_TO_HER = re.compile(r"\b(latam|latin america|central america|the americas|americas|worldwide|"
                          r"anywhere in the world|work from anywhere)\b", re.IGNORECASE)
_COUNTRY_ONLY = re.compile(
    r"\b(?:only|exclusively)\b[^.\n]{0,25}\b(colombia|brazil|mexico|argentina|chile|peru|uruguay|"
    r"costa rica|guatemala|ecuador|venezuela|bolivia|paraguay|dominican|us|usa|united states|canada)\b|"
    r"\b(colombia|brazil|mexico|argentina|chile|peru|uruguay|costa rica|guatemala|ecuador|venezuela|"
    r"bolivia|paraguay|dominican|usa|united states|canada)\b[^.\n]{0,12}\bonly\b", re.IGNORECASE)


# 2026-10-18: the LATAM overrule answers ONE question — is Panama inside LATAM? A veto about WHERE THE WORK
# HAPPENS (travel, on-site, office, hybrid, relocation, commute, not fully remote) is a different question,
# and in the 12-17 Oct overrides the judge was right on both such vetoes that reached HubSpot, and Elena
# rejected both: Niuro FDE ("requires travel to the US"; posting: "Able to travel to the US for up to two
# weeks") and Pursuit ("does not specify that it is fully remote"; posting: "Tu - Th on site").
# The veto stands only when the POSTING itself says so too. _RESIDENCE_REASON is deliberately NOT used:
# "based in" / "located in" is the unreliable country-claim wording this overrule exists to correct.
_WORKPLACE_REASON = re.compile(r"\b(?:travel|on.?site|in.?office|hybrid|relocat|commut|fully remote)", re.IGNORECASE)
_WORKPLACE_IN_POSTING = re.compile(r"\b(?:travel|on.?site|hybrid|in.?office|relocat)", re.IGNORECASE)


def latam_veto_is_wrong(title: str, location: str, desc: str, reason: str = "") -> bool:
    """True when a criterion-2 (location) veto contradicts criterion 2 itself.

    Seen in production 28 Sep 2026: "Senior Solutions Engineer - LATAM @ Fin" vetoed as "LATAM may
    exclude Panama" — 3/3 runs with the old prompt, with no feedback at all, and even after an explicit
    "Panama is in Latin America" line. A prompt could not fix it, so the criterion is enforced here.
    A listing open to LATAM / the Americas / worldwide includes her UNLESS it also names a country list
    or a single country that excludes Panama — fit_gate's rosters, or "Colombia only".

    `reason` (optional, 18 Oct 2026): the judge's own reason. A travel / on-site / office / hybrid /
    relocation / commute / "fully remote" veto is kept when the posting states it too. Empty = as before.
    """
    try:
        from .fit_gate import is_source_default_location
        # A label our own source adapter wrote is not the employer stating LATAM (2026-09-28).
        claimed = "" if is_source_default_location(location) else (location or "")
    except Exception:
        return False
    blob = f"{title or ''}\n{claimed}\n{desc or ''}"
    if not _OPEN_TO_HER.search(blob) or _COUNTRY_ONLY.search(blob):
        return False
    try:
        # 2026-09-28: ask the gate what the posting STATES (rosters, US-only, a time-zone range
        # without UTC-5, a country lock) — the replay on real postings caught this overrule
        # releasing three correct location vetoes. The old roster check is a subset of this one.
        from .fit_gate import location_excludes_her
        if location_excludes_her(title, location, desc):
            return False
    except Exception:
        return False
    if reason and _WORKPLACE_REASON.search(reason) and \
            _WORKPLACE_IN_POSTING.search(f"{title or ''}\n{location or ''}\n{desc or ''}"):
        logger.info(f"⚖️ location veto KEPT (the judge cites travel/on-site/office and the posting states it): "
                    f"'{(title or '')[:60]}' — judge said: {reason[:80]}")
        return False
    return True


_US_TZ_REASON = re.compile(r"\b(pacific|mountain|pt|mt|pst|pdt|mst|mdt)\b|utc\s*[-–−]\s*[78]\b", re.IGNORECASE)
_HOURS_REASON = re.compile(r"overlap|hours|time\s*-?\s*zone|schedule", re.IGNORECASE)
_RESIDENCE_REASON = re.compile(r"resid|citizen|authori[sz]|visa|\bus[- ]only\b|u\.s\.\s*only|united states only|"
                               r"must (?:be|live)|located in|based in", re.IGNORECASE)


def timezone_veto_is_wrong(reason: str, title: str, location: str, desc: str) -> bool:
    """True when a criterion-2 veto rests only on US Mountain/Pacific working hours.

    Seen 7 Oct 2026: "Epoch AI - Product Manager, Website" (fully remote, "at least 3 hours of overlap
    with Pacific time") vetoed as "incompatible with her UTC-5 schedule". Panama is UTC-5 all year, so
    Pacific 9:00-17:00 is 11:00-19:00 there. On 12 Oct the live judge vetoed it again WITH the new
    Pacific line in the prompt — a prompt could not fix it, so, like the LATAM rule, it is enforced
    here. The veto stands if the reason also names residence/citizenship/work authorisation, or the
    posting itself locks the country (the same location check the LATAM overrule uses).
    """
    if not (_US_TZ_REASON.search(reason or "") and _HOURS_REASON.search(reason or "")):
        return False
    if _RESIDENCE_REASON.search(reason or ""):
        return False
    if _COUNTRY_ONLY.search(f"{title or ''}\n{location or ''}\n{desc or ''}"):
        return False
    try:
        from .fit_gate import location_excludes_her
        if location_excludes_her(title, location, desc):
            return False
    except Exception:
        return False
    return True


_CRIT6_REASON = re.compile(r"^\s*(criterion\s*)?6\b|\bpay\b[^.]{0,40}\bfloor\b", re.IGNORECASE)
_STATED_PAY = re.compile(
    r"(\$|us\$|usd|eur|€|£|mxn|brl|cop)\s?\d|"
    r"\d[\d,.]*\s?(k\b|usd\b|eur\b|dollars\b|/\s?(h|hr|hour|mo|month|yr|year)\b|"
    r"per\s+(hour|month|year|annum)\b|an hour\b|a month\b|a year\b)", re.IGNORECASE)


def pay_veto_is_wrong(desc: str) -> bool:
    """True when a criterion-6 (pay) veto cites pay the listing never states.

    Seen 28 Sep 2026 on the live judge: an otherwise-passing listing plus one sentence asking for the
    APPLICATION answers to be written without AI was rejected 4/4 as "6 Pay below her floor" — the
    listing states no pay at all (control without that sentence: approved 4/4). Criterion 6 says
    unstated pay is NOT a reason, so a pay veto with no number anywhere in the listing is enforced
    here. The full description is checked, not the 1,500 chars the judge saw, so pay stated further
    down is never overruled. The ingest's own code pay floor still applies independently.

    The judge also wrote "6 Pay below her floor; the assessment disqualifies the use of AI tools" for
    a listing that bans AI in the hiring test — right verdict, wrong label (disqualifier (v)). So a
    listing with a STATED AI ban is never overruled here, whatever number the reason carries.
    """
    stated = bool(_STATED_PAY.search(desc or ""))
    if stated:
        # 18 Dec 2026: pay IS stated, and the veto may still be wrong — free Gemini rejected "$2.9K – $3.7K" as
        # "maximum below $3,000". The ingest's own pay floor (salary_gate: the TOP of the range decides) is the
        # one source for this question; when it says the stated pay clears the floor, the veto is wrong.
        # Monthly or yearly figures only: an hourly, daily or weekly rate may be part-time, so there the
        # judge may be right and the veto stands (evals/test_learned_rules: "$20/hr" keeps it).
        try:
            from .salary_gate import salary_verdict
            verdict, _best, evidence = salary_verdict(description=desc or "")
            if verdict != "ok" or re.search(r"hour|\bhr\b|/\s*h\b|week|\bwk\b|\bday\b|daily", evidence or "", re.I):
                return False
        except Exception:
            return False                  # cannot read the pay → keep the veto
    try:
        from .fit_gate import no_ai_allowed
        return not no_ai_allowed(desc or "")
    except Exception:
        return False                      # cannot check the ban → keep the veto


_RECENT_MARK = "REAL RECENT OUTCOMES from Elena's own pipeline"
_REMINDER_MARK = "REMINDER: a listing SILENT on location"


def _with_similar(feedback: str, similar: str) -> str:
    """Swap the RECENT examples for her verdicts on the most SIMILAR postings; lessons and the
    closing reminder stay exactly where they are."""
    if not similar:
        return feedback
    start = feedback.find(_RECENT_MARK)
    rem = feedback.find(_REMINDER_MARK)
    if start == -1:
        head, tail = (feedback[:rem], feedback[rem:]) if rem != -1 else (feedback.rstrip("\n") + "\n", "")
        return f"{head}{similar}\n{tail}" if tail else f"{head}{similar}\n\n"
    end = rem if rem != -1 else len(feedback)
    tail = feedback[end:] if rem != -1 else "\n"
    return f"{feedback[:start]}{similar}\n{tail}"


def _examples_mode() -> str:
    """'recent' (default: the 12+12 most recent outcomes) or 'similar' (RAG over her decisions).
    Read at call time from the environment or .env, so it flips without a code change."""
    try:
        return (_key("VJH_JUDGE_EXAMPLES") or "recent").lower()
    except Exception:
        return "recent"


_CODING_REASON = re.compile(r"software[- ]engineer|software develop|\bcoding\b|disqualifier|back-?end|hand-?writ", re.IGNORECASE)


def _rejudge(prompt: str, settled_criterion: int, why: str) -> tuple:
    """Ask once more after a veto was overruled: is there any OTHER reason to reject?

    14 Dec 2026, a "Senior AI Architect" listing: the judge vetoed on location (wrongly, it is open to Central
    America), the overrule returned "approved", and nobody asked about the years of hand-written software
    engineering the same posting demands. The judge names ONE reason, so overruling it says nothing about
    the other criteria. Asked again with the location settled it named that requirement 4/4.
    Returns (False, reason) ONLY for a coding reason: the replay of 14 Dec showed a free second veto dropping
    "SEO / AEO Specialist" (her GEO lane) as "generic SEO". Any other reason, no answer, unreadable JSON or the
    same criterion again -> (True, "") = the behaviour before this function.
    """
    note = (f"ALREADY CHECKED BY CODE: criterion {settled_criterion} is MET for this job ({why}). "
            f"Do not reject for criterion {settled_criterion}. Judge all the OTHER criteria.\n\nJOB:\n")
    head, sep, tail = prompt.rpartition("JOB:\nTitle:")
    if not sep:
        return True, ""
    text, _ = _call_llm(f"{head}{note}Title:{tail}")
    m = re.search(r'\{[^{}]*\}', text or "", re.DOTALL)
    try:
        result = json.loads(m.group()) if m else {}
    except Exception:
        return True, ""
    reason = str(result.get("reason", ""))[:120]
    if result.get("fit", True) or re.match(rf"^\s*(?:criterion\s*)?{settled_criterion}\b", reason, re.IGNORECASE):
        return True, ""
    if not _CODING_REASON.search(reason):
        return True, ""
    return False, reason


def judge_fit(title: str, company: str, location: str, desc: str, url: str = None) -> tuple:
    """Judge a job against Elena's criteria. Returns (is_fit: bool, reason: str).
    FAIL-OPEN: returns (True, ...) if no provider is available.
    `url` is optional and only used so a replay never retrieves the job's own decision."""
    # 2026-09-28: a location our source adapter WROTE ("Remote — LATAM / Americas" when Torre gives
    # no countries) is shown to the judge as what it is. The replay on real postings had every model
    # answer "open to LATAM/Americas" for employers that said EU-only or Canada/UK/US. The gates keep
    # the label unchanged; only the judge's reading of it changes.
    shown_location = location or ""
    try:
        from .fit_gate import is_source_default_location
        if is_source_default_location(shown_location):
            shown_location = "not stated by the employer (remote)"
    except Exception:
        pass
    feedback = _feedback_block()
    mode = _examples_mode()
    if mode in ("similar", "similar_applied"):
        # 2026-09-28 RAG: her verdicts on the postings most like this one (src/core/decision_memory.py,
        # ported from EspaLuz). Any failure returns "" and the recent examples stay.
        # "similar_applied" retrieves only jobs she APPLIED to — her rejections already reach the
        # judge through the lessons, with her reasons.
        try:
            from .decision_memory import similar_block
            labels = ("APPLIED",) if mode == "similar_applied" else ("APPLIED", "REJECTED")
            feedback = _with_similar(feedback, similar_block(title, company, shown_location, desc,
                                                              exclude_url=url, labels=labels))
        except Exception:
            pass
    prompt = _PROMPT.format(
        feedback=feedback,
        title=(title or "")[:160], company=(company or "")[:80],
        location=shown_location[:80], desc=(desc or "")[:1500])
    text, errors = _call_llm(prompt)

    if not text:
        why = "; ".join(errors) or "no provider attempted"
        # LOUD, with the actual provider errors. Elena asked for exactly this: if the
        # judge cannot work, it must say so and say why. Still fail-open so lead flow
        # continues — but the caller labels the job as unjudged, so it can never be
        # mistaken for one the judge approved.
        logger.warning(
            f"⚖️ {JUDGE_UNAVAILABLE} — no LLM could screen '{(title or '')[:60]}' "
            f"@ {(company or '')[:40]}. Providers: {why}"
        )
        return True, f"{JUDGE_UNAVAILABLE}: {why}"[:300]

    m = re.search(r'\{[^{}]*\}', text, re.DOTALL)
    if not m:
        # 18 Dec 2026: free Gemini sometimes stops mid-answer AFTER writing the verdict ('{"fit": false, "reason":
        # "4. Seats…' with no closing brace). The verdict is the first field: keep it instead of failing open.
        cut = re.search(r'"fit"\s*:\s*(true|false)', text, re.IGNORECASE)
        if cut:
            why_cut = re.search(r'"reason"\s*:\s*"([^"]*)', text)
            text = json.dumps({"fit": cut.group(1).lower() == "true",
                               "reason": ((why_cut.group(1) if why_cut else "") + " [answer cut off; verdict kept]")})
            m = re.search(r'\{[^{}]*\}', text, re.DOTALL)
    if not m:
        logger.warning(f"⚖️ {JUDGE_UNAVAILABLE} — model replied but no JSON found "
                       f"for '{(title or '')[:60]}': {text[:120]}")
        return True, f"{JUDGE_UNAVAILABLE}: model returned no JSON"
    try:
        result = json.loads(m.group())
    except Exception as e:
        logger.warning(f"⚖️ {JUDGE_UNAVAILABLE} — JSON parse failed "
                       f"for '{(title or '')[:60]}': {str(e)[:100]}")
        return True, f"{JUDGE_UNAVAILABLE}: JSON parse failed"
    fit, reason = bool(result.get("fit", True)), str(result.get("reason", ""))[:120]
    if not fit and (_CRIT2_REASON.match(reason) or _CRIT1_LOCATION_REASON.match(reason)) \
            and latam_veto_is_wrong(title, location, desc, reason):
        logger.info(f"⚖️ location veto OVERRULED (listing is open to LATAM/Americas, no roster excludes "
                    f"Panama): '{(title or '')[:60]}' @ {(company or '')[:40]} — judge said: {reason[:80]}")
        ok, other = _rejudge(prompt, 2, "the listing is open to Panama")
        if not ok:
            logger.info(f"⚖️ second question: another reason to reject '{(title or '')[:60]}' — {other[:100]}")
            return False, other
        return True, f"criterion-2 veto overruled — LATAM-open listing ({reason[:70]})"
    if not fit and _CRIT2_REASON.match(reason) and timezone_veto_is_wrong(reason, title, location, desc):
        logger.info(f"⚖️ time-zone veto OVERRULED (US Mountain/Pacific hours fit Panama UTC-5): "
                    f"'{(title or '')[:60]}' @ {(company or '')[:40]} — judge said: {reason[:80]}")
        ok, other = _rejudge(prompt, 2, "US working hours fit Panama, UTC-5")
        if not ok:
            logger.info(f"⚖️ second question: another reason to reject '{(title or '')[:60]}' — {other[:100]}")
            return False, other
        return True, f"criterion-2 veto overruled — US time-zone overlap fits UTC-5 ({reason[:60]})"
    if not fit and _CRIT6_REASON.search(reason) and pay_veto_is_wrong(desc):
        # 18 Dec 2026: two different truths now reach this line — no pay stated, or stated pay that clears the
        # floor. The second question and the note must say the TRUE one.
        settled = ("the stated pay clears her $3,000 monthly floor (the top of the range decides)"
                   if _STATED_PAY.search(desc or "") else "the listing states no pay")
        logger.info(f"⚖️ pay veto OVERRULED ({settled}): '{(title or '')[:60]}' @ "
                    f"{(company or '')[:40]} — judge said: {reason[:80]}")
        ok, other = _rejudge(prompt, 6, settled)
        if not ok:
            logger.info(f"⚖️ second question: another reason to reject '{(title or '')[:60]}' — {other[:100]}")
            return False, other
        short = "listing states no pay" if settled.startswith("the listing") else "stated pay clears the floor"
        return True, f"criterion-6 veto overruled — {short} ({reason[:70]})"
    return fit, reason


def judge_health() -> tuple:
    """
    Can the judge actually judge right now? Returns (ok: bool, detail: str).

    A cheap live probe for status checks and the eval harness, so "the judge is
    working" is something you verify rather than assume.
    """
    text, errors = _call_llm('Reply with exactly this JSON: {"fit": true, "reason": "health check"}')
    if text:
        return True, "judge reachable"
    return False, "; ".join(errors) or "no provider attempted"
