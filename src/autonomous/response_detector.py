"""
🧠 AI-POWERED RESPONSE DETECTION & AUTO-TRIAGE

This is the GENIUS feature that closes the loop:
- Monitors inbox for responses to applications
- Uses Claude AI to classify: POSITIVE, REJECTION, QUESTION, SPAM
- Sends INSTANT Telegram alerts for hot leads
- Tracks outcomes for success prediction model
- Can auto-draft responses to questions

Author: VibeJobHunter + AI Co-Founders
Date: December 2025
Version: 1.0_GENIUS_RESPONSE_DETECTION
"""

import os
import re
import json
import asyncio
import logging
from datetime import datetime, timedelta
from typing import Optional, Dict, List, Tuple
from enum import Enum

from ..utils.model_config import groq_model, sonnet_model
from ..utils.claude_helper import call_claude_sync  # THE one Groq model switch (GROQ_MODEL env)
from dataclasses import dataclass
import imaplib
import email
from email.header import decode_header, make_header

logger = logging.getLogger(__name__)


def _header_text(raw) -> str:
    """A header in its own charset, every encoded piece joined (23 Oct 2026).

    It used to keep only decode_header()[0] and decode it as UTF-8 with errors='ignore': Pitz's Outlook mail
    (Windows-1252) became the HubSpot deal "Envo de caso prctico  Proceso de seleccin".
    """
    if not raw:
        return ""
    try:
        return str(make_header(decode_header(raw)))
    except Exception:
        return str(raw)


def _payload_text(part) -> str:
    """A body part decoded with the charset it declares (same 23 Oct bug as _header_text)."""
    payload = part.get_payload(decode=True)
    if not payload:
        return ""
    charset = part.get_content_charset() or "utf-8"
    try:
        return payload.decode(charset, errors="replace")
    except LookupError:                       # an unknown charset name
        return payload.decode("utf-8", errors="replace")

# ── Circuit breaker for the Claude primary (28 Sep 2026) ─────────────────────
# Anthropic credits have been at zero since 17 Aug; every classification still tried Claude Sonnet
# first — ~300 failed calls a day — before the provider chain answered. After a "credit balance"
# refusal, Claude is skipped for 6 hours and the chain classifies directly; then it is tried again,
# so a top-up is picked up on its own. Any other error does not trip it.
import time as _time
_ANTHROPIC_COOLDOWN_S = 6 * 3600
_anthropic_skip_until = 0.0


class _ClaudeSkipped(Exception):
    """Claude is in cooldown or not configured: go straight to the provider chain."""


def _parse_classification(text: str) -> Optional[dict]:
    """The model's classification JSON, whatever wrapper it came in; None when there is none.

    6 Dec 2026: from 31 Oct every Claude answer here died in json.loads ("Expecting property name enclosed in double
    quotes: line 1 column 2") — 344 times while the 18 Nov–3 Dec Max-plan credit was there, so Gemini sorted every email
    and the paid Claude answers were thrown away. The old reader took the FIRST brace-pair it found ({[^{}]*}), so any
    stray {…} before the real object broke it. Now: the whole text, then fenced, outermost and every flat {…} candidate,
    with curly quotes straightened; the first one that is an object carrying "classification" wins.
    """
    if not text:
        return None
    t = text.strip().replace("“", '"').replace("”", '"')
    fenced = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.IGNORECASE).strip()
    cands = [t, fenced]
    if "{" in t and "}" in t:
        cands.append(t[t.find("{"): t.rfind("}") + 1])
    cands += re.findall(r"\{[^{}]*\}", t, re.DOTALL)
    for c in cands:
        try:
            obj = json.loads(c)
        except (ValueError, TypeError):
            continue
        if isinstance(obj, dict) and "classification" in obj:
            return obj
    # 18 Dec 2026: free Gemini sometimes stops mid-answer ('…"analysis": "…This is a partnership/' — 311 chars, no
    # closing brace), AFTER it wrote the verdict. The verdict is the first field: keep it rather than drop to keywords.
    m = re.search(r'"classification"\s*:\s*"([A-Za-z]+)"', t)
    if m:
        c = re.search(r'"confidence"\s*:\s*([0-9]+(?:\.[0-9]+)?)', t)
        a = re.search(r'"analysis"\s*:\s*"([^"]*)', t)
        return {"classification": m.group(1), "confidence": min(1.0, float(c.group(1))) if c else 0.5,
                "analysis": (a.group(1) if a else "") + " [answer was cut off; verdict kept]"}
    return None

# ═══════════════════════════════════════════════════════════════════════════════
# MAILBOXES — employers do not all write to the same inbox
#
# Until 23 Aug 2026 this detector read Zoho only. Job-board replies land in
# GMAIL: that day a Contractor Marketing Pros interview request arrived from
# a job board replied to the gmail address and nothing fired, because the detector
# was watching a mailbox employers never write to. Every component was correct
# and the system was still blind — coverage, not correctness.
#
# A mailbox with no password configured is skipped silently, so adding one is
# purely additive and this keeps working with Zoho alone.
# ═══════════════════════════════════════════════════════════════════════════════
MAILBOXES = (
    {"name": "zoho", "host": "imappro.zoho.com", "port": 993,
     "user_env": "ZOHO_EMAIL", "pass_env": "ZOHO_APP_PASSWORD",
     "default_user": "aipa@" "aideazz.xyz"},
    {"name": "gmail", "host": "imap.gmail.com", "port": 993,
     "user_env": "GMAIL_EMAIL", "pass_env": "GMAIL_APP_PASSWORD",
     "default_user": ""},
)

# Booking-link hosts. Detection is DELIBERATELY deterministic rather than
# LLM-classified: a scheduling link is an unambiguous fact, and a regex cannot
# hallucinate one or miss it during a provider outage. The LLM still judges
# tone; this only decides "did they hand her a calendar".
BOOKING_LINK_RE = re.compile(
    r"https?://(?:www\.)?("
    r"meetings\.hubspot\.com|meetings-eu1\.hubspot\.com|calendly\.com|"
    r"cal\.com|savvycal\.com|zcal\.co|tidycal\.com|koalendar\.com|"
    r"app\.usemotion\.com|scheduler\.zoom\.us"
    r")/[^\s<>\"')]+",
    re.IGNORECASE,
)

INTERVIEW_PHRASES = (
    "set up an interview", "schedule an interview", "book a call", "book a time",
    "book a 30", "schedule a call", "schedule a time", "find a time",
    "pick a slot", "grab a time", "hop on a call", "interview with",
    "meet the team", "next step",
)


# 15 Oct 2026: Elena's OWN scheduler links come back quoted inside client replies (Lead Concierge ends every
# answer with her Calendly). They are never an employer's booking link.
_OWN_SCHEDULERS = tuple(h.strip().lower() for h in os.environ.get(
    "VJH_OWN_SCHEDULER_LINKS", "calendly.com/elena_revicheva,calendly.com/elena-aideazz").split(",") if h.strip())


def extract_booking_link(text):
    """Return the first scheduling URL found in the text that is not Elena's own, or None."""
    if not text:
        return None
    # Only the sender's own words: a link inside the quoted thread ("On … wrote:", "> …") is usually HER
    # link coming back (Lead Concierge coffee-chat, a $100 diagnostic one-off Calendly), not their invite.
    text = re.split(r"\n[^\n]{0,4}On [^\n]{0,200}wrote:", text, maxsplit=1, flags=re.IGNORECASE)[0]
    text = "\n".join(ln for ln in text.split("\n") if not ln.lstrip().startswith(">"))
    for m in BOOKING_LINK_RE.finditer(text):
        url = m.group(0).rstrip(".,);")
        if not any(h in url.lower() for h in _OWN_SCHEDULERS):
            return url
    return None


def looks_like_interview_request(subject, body):
    """
    True when the message hands Elena a way to book time.

    A booking link alone is sufficient — that IS the interview request. The
    phrase list is a fallback for employers who propose times in prose, and it
    is only trusted alongside interview-ish wording so newsletters stay out.
    """
    blob = ((subject or "") + "\n" + (body or "")).lower()
    if extract_booking_link(blob):
        return True
    return any(p in blob for p in INTERVIEW_PHRASES) and (
        "interview" in blob or "call" in blob
    )


def google_calendar_template_url(title, details=""):
    """
    A prefilled Google Calendar link — two taps to save, and crucially NO new
    credential. Writing to her calendar directly needs an OAuth grant only she
    can give; this needs none, so the loop closes now rather than after an auth
    dance. Gap 4 (a real calendar watcher) can take that grant later.
    """
    from urllib.parse import quote_plus
    return (
        "https://calendar.google.com/calendar/render?action=TEMPLATE"
        "&text=" + quote_plus(str(title)[:120])
        + "&details=" + quote_plus(str(details)[:800])
        + "&ctz=America/Panama"
    )


# ═══════════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════════════════════

RESPONSE_DETECTOR_VERSION = "1.0_GENIUS_RESPONSE_DETECTION"

# ═══════════════════════════════════════════════════════════════════════════════
# SENDER BLOCKLIST (May 24 2026 - additive noise filter)
# Senders matching these domain patterns are platform notifications, calendar
# reminders, or newsletters - NOT real recruiter responses. They get skipped
# in Telegram alerts and HubSpot stage updates (but ARE still saved to SQLite
# for review).
# ═══════════════════════════════════════════════════════════════════════════════
BLOCKED_SENDER_DOMAINS = (
    "torre.ai",              # 17 of 71 false positives - platform notifications
    "substack.com",          # 11 - newsletter delivery
    "outlier.ai",            # 10 - data-labeling platform notifications
    "zohocalendar.com",      # 7  - calendar reminders for already-scheduled meetings
    "notify.mindrift.ai",    # 3
    "mindrift.ai",
    "hireflix.com",          # 2  - automated video-interview platform
    "onhires.com",           # 3
    "noreply",
    "no-reply",
    "newsletter",
    "@mailer.zohocliq.com",  # Cliq chat notifications
    "@zohostore.com",
    "automated@",
    "notifications@",
    "support@" "scalearmycareers.com",
    # Our OWN domain (Sep 30 2026). The portfolio form mails aipa@ a copy of every CLIENT inquiry
    # ("[AIdeazz] Inquiry — <name>", From: AIdeazz <aipa@...>). It was read as an employer QUESTION
    # and became a [HIRING-VJH-LEAD] deal + cover letter. No employer writes from our domain.
    "@" "aideazz.xyz",
    # Boardy (Oct 7 2026, Elena): an AI networking assistant that emails intros from its own domain. Every
    # intro, "Re:" and calendar invite became a NEW [HIRING-VJH-LEAD] deal + cover letter (17 by 7 Oct), and
    # reply-radar then re-noted all of them, so the morning brief showed them as "NEW" daily. Not employers.
    "boardy.ai",
    "github.com",            # 27 Oct 2026: repo notifications, scored "unknown 1.00" — noise by name
)

# 27 Oct 2026 — words that block a sender only because it SAYS no-reply. Employers send from those addresses too:
# in 30 days the blocklist silently dropped 14 Valce Talent + 2 Sumsub + 2 ioet (all Teamtailor ATS relays) and 4
# CI&T hiring mails the classifier had scored hot. A hot mail blocked ONLY by one of these still alerts.
GENERIC_BLOCK_PATTERNS = ("noreply", "no-reply", "newsletter", "automated@", "notifications@")


# 2026-10-26 — senders the blocklist must NOT swallow. Turing's recruiters write from the platform's no-reply address
# ("This is Sushmita, and I am a Recruiter at Turing… Review Job Description and Submit Job Interest"); the
# generic "no-reply" pattern dropped it with "blocked sender, NOT alerting/pushing" while the classifier had
# scored it positive 0.95. Elena has real Turing deals (contractsent, 2026-08/09): a platform she earns on
# is not newsletter noise. Checked before the blocklist; everything else is as it was.
BLOCKED_SENDER_EXCEPTIONS = (
    "@turing.com",
)

# 2026-10-27 — no-reply addresses that carry a MESSAGE FROM A PERSON. A read-only audit of 14 days found 8
# "Paul / Sofia / Montserrat / Alexandra / Ahmed just messaged you" LinkedIn mails and a "Sofia I sent you a
# message 3 days ago" that the "noreply@" calendar skip dropped BEFORE classification, and the blocklist's
# "noreply" pattern would have dropped AFTER it. Workable relays recruiters from a no-reply address too. These
# skip neither filter; the classifier decides (profile-view counts and digests still come back SPAM).
PERSON_MESSAGE_SENDERS = (
    "messaging-digest-noreply@" "linkedin.com",
    "messages-noreply@" "linkedin.com",
    "inmail-hit-reply@" "linkedin.com",
    "@candidates.workablemail.com",
)
BLOCKED_SENDER_EXCEPTIONS = BLOCKED_SENDER_EXCEPTIONS + PERSON_MESSAGE_SENDERS

# 2026-10-27 — every folder an employer's mail can land in. Gmail filed 8 LinkedIn person-messages and a micro1
# recruiter mail in Spam in 14 days; the detector read INBOX only, so they were never judged.
MAILBOX_FOLDERS = {
    # 2026-12-09 (Elena: "all folders are being read"): Zoho's own filters move mail into Notification and
    # Newsletter, and the detector never opened them. A 30-day scan found 85 + 120 mails there, including
    # Teamtailor and Ashby hiring-system mail and every DataVendor buyer roundup (the "AI product company"
    # request came that way). Archive too. Gmail needs nothing more: INBOX holds every tab.
    "zoho": ("INBOX", "Spam", "Notification", "Newsletter", "Archive"),
    "gmail": ("INBOX", "[Gmail]/Spam"),
}


# ═══════════════════════════════════════════════════════════════════════════════
# DATA BUYERS (9 Dec 2026, Elena)
# Mail from data-buying platforms is a SELLING thread, not a job reply. The job classifier dropped every
# DataVendor mail (0 log lines since 1 Dec), and an alert on all of it would flood her Telegram: most such
# buyers want MANUALLY written code or enterprise records, which she does not sell (Fermatix and a
# Turing-linked buyer said no for that reason). So the rule is deterministic, no model:
#   alert  = it is about HER listing (offer / accepted / declined / message / question / purchase), or it
#            names AI products, agent or LLM traces, coding agents, AI-built code;
#   silent = anything else (finance archives, legal files, manually-written code only).
# Platform domains are judged here; person-to-person buyers (Fermatix) still go through the classifier.
# ═══════════════════════════════════════════════════════════════════════════════
def _domain_list(env_name, default):
    raw = os.getenv(env_name, default)
    return tuple(d.strip().lower().lstrip("@") for d in raw.split(",") if d.strip())


def _sender_host(from_email):
    s = (from_email or "").lower()
    return s[s.rfind("@") + 1:] if "@" in s else ""


def _host_in(host, domains):
    return any(host == d or host.endswith("." + d) for d in domains)


DATA_BUYER_AI_TERMS = (
    "ai product", "agent and llm", "agent trace", "llm trace", "agent session", "llm session",
    "coding agent", "ai coding", "claude code", "codex", "cursor", "openhands", "cline",
    "langfuse", "langsmith", "openrouter", "ai-generated code", "ai generated code",
    "ai-assisted", "ai assisted", "ai-built", "agentic", "model trace", "tool call",
    "language model", "llm app", "ai chat", "ai assistant",
)
DATA_BUYER_MANUAL_ONLY = (
    "human-written", "human written", "manually written", "manually coded", "hand-written",
    "handwritten code", "written by humans", "no ai-generated", "no ai generated",
)
_LISTING_EVENT = re.compile(r"\b(offer|offers|accepted|declined|rejected|message|question|interested|purchase|purchased|sold|payout sent|withdrawn)\b", re.I)


def data_buyer_verdict(from_email, subject, body):
    """None when the sender is not a data-buying platform. Otherwise {alert, why, lines}."""
    if not _host_in(_sender_host(from_email), _domain_list("VJH_DATA_BUYER_PLATFORMS", "datavendor.ai")):
        return None
    subject = subject or ""
    text = (subject + "\n" + (body or "")).lower()
    if _LISTING_EVENT.search(subject):
        return {"alert": True, "why": "about your listing", "lines": [subject]}
    hits = [t for t in DATA_BUYER_AI_TERMS if t in text]
    manual = [t for t in DATA_BUYER_MANUAL_ONLY if t in text]
    if not hits:
        return {"alert": False, "why": "not about AI products", "lines": []}
    if manual:
        return {"alert": False, "why": "wants manually written code (" + manual[0] + ")", "lines": []}
    lines = []
    for raw in (body or "").splitlines():
        ln = raw.strip()
        if ln and any(t in ln.lower() for t in DATA_BUYER_AI_TERMS) and ln not in lines:
            lines.append(ln[:220])
        if len(lines) >= 6:
            break
    return {"alert": True, "why": "AI products: " + ", ".join(hits[:4]), "lines": lines or [subject]}


# ═══════════════════════════════════════════════════════════════════════════════
# WATCHED REPLIES (10 Dec 2026, Elena: "all my folders inside zoho and gmail 24/7 monitored for such kinds of
# replies"). She asked Anthropic support how Explore creators get invited (conversation 215477242274824); the
# answer comes by e-mail. The job classifier would read it as "not a job reply" and stay silent. So, no model:
#   alert  = the mail carries a watched id (VJH_WATCH_IDS) anywhere, or comes from a watched sender
#            (VJH_WATCH_SENDERS, by domain or display name) AND is about support / a reply / Explore;
#   silent = other mail from those senders (product news, receipts), said once in the log.
# Rides the data-buyer delivery (Telegram only, one alert per sender + subject, never a HubSpot deal).
# ═══════════════════════════════════════════════════════════════════════════════
# Judged on the SUBJECT only: every Anthropic mail footer says "support" or "reply", and a 60-day dry run on her
# real mail (10 Dec) gave 19 false alerts (receipts, product news, model retirements) when the body counted.
_WATCH_TOPIC = re.compile(r"(^re:|support|conversation|ticket|explore|creator|invit|replied|response to your|your question|your request)", re.I)


def watched_reply_verdict(from_email, from_name, subject, body):
    """None when the mail is not watched. Otherwise {alert, why, lines}."""
    subject = subject or ""
    text = subject + "\n" + (body or "")
    ids = [i for i in _domain_list("VJH_WATCH_IDS", "215477242274824") if i in text]
    senders = _domain_list("VJH_WATCH_SENDERS", "anthropic.com,claude.com")
    name = (from_name or "").lower()
    # Display name only for "anthropic" (help desks may send from a vendor domain). Never "claude": a recruiter
    # called Claude must stay on the job path.
    by_sender = _host_in(_sender_host(from_email), senders) or "anthropic" in name
    if not ids and not by_sender:
        return None
    if not ids and not _WATCH_TOPIC.search(subject.strip()):
        return {"alert": False, "why": "watched sender, not a reply or support mail", "lines": []}
    lines = [ln.strip()[:220] for ln in (body or "").splitlines() if ln.strip()][:6]
    why = ("watched id " + ids[0]) if ids else ("watched sender " + (_sender_host(from_email) or name))
    return {"alert": True, "why": why, "lines": lines or [subject]}


# ═══════════════════════════════════════════════════════════════════════════════
# FILM FESTIVAL ANSWERS (12 Dec 2026, Elena: "I do not have time to monitor my email"). Her film MORTAL KOMBAT is at
# three festivals through FilmFreeway: Bogota (answer by 15 Feb 2027), DELETE TV (14 Mar), Cadence (15 Mar). The calendar
# skip below drops every "noreply@" sender, and FilmFreeway writes from noreply@, so an answer would have been lost.
# No model:
#   alert  = FilmFreeway mail naming one of the festivals or the film; mail from a festival's own domain; or any
#            sender naming a festival together with the film or with her entry;
#   silent = FilmFreeway marketing (m.filmfreeway.com), receipts, festival spotlights, DCP offers.
# The yes/no guess is only a headline; the alert always says to open the mail. Same delivery as WATCHED REPLIES.
# ═══════════════════════════════════════════════════════════════════════════════
FESTIVAL_NAMES = (
    ("Bogotá erotic film showcase", re.compile(r"muestra\s+de\s+cine\s+er[oó]tico|mceppb7072", re.I)),
    ("DELETE TV", re.compile(r"\bdelete[\s-]?tv\b", re.I)),
    ("Cadence Video Poetry", re.compile(r"cadence\s+video\s+poetry", re.I)),
)
_FESTIVAL_FILM = re.compile(r"mortal\s+kombat", re.I)
_FESTIVAL_ENTRY = re.compile(r"\b(your (film|submission|project|entry)|official selection|selected|tu (pel[ií]cula|obra|corto\w*)|su (pel[ií]cula|obra)|seleccionad\w*)\b", re.I)
_FESTIVAL_NOISE = re.compile(r"checkout success|receipt|\bdcp\b|spotlight|% off|\$\d+ off|newsletter", re.I)
_FESTIVAL_NO = re.compile(r"unfortunately|regret|not (been )?selected|unable to (include|select|accept)|lamentamos|no (ha|fue) (sido )?seleccionad", re.I)
_FESTIVAL_YES = re.compile(r"congratulations|(has|have) been (selected|accepted)|you('re| are| were) (selected|accepted|in)\b|official selection|felici(taciones|dades)|ha sido seleccionad|fue seleccionad", re.I)


# 13 Dec 2026: Niio (digital art platform), Open Call Art Program S1, film AREAREA submitted 12 Oct 2026. It notifies only
# artists it selects, and its robot sender also sends promotions, so only mail about the submission alerts.
_NIIO_ENTRY = re.compile(r"\barearea\b|mortal\s+kombat|open call|art program s1|your (submission|application|artworks?)\b.{0,80}\b(selected|accepted|review|approved|declined)|curatorial (team|committee)|curator@|curatorial@", re.I)
_NIIO_NOISE = re.compile(r"ready for preview|finished processing|submitted successfully|failed processing", re.I)


def festival_reply_verdict(from_email, from_name, subject, body):
    """None when the mail is not about her festival entries. Otherwise {alert, why, lines, tag}."""
    subject = subject or ""
    host = _sender_host(from_email)
    text = re.sub(r"\s+", " ", subject + " \n " + (from_name or "") + " \n " + (body or ""))
    names = [n for n, rx in FESTIVAL_NAMES if rx.search(text)]
    film = bool(_FESTIVAL_FILM.search(text))
    if _host_in(host, ("niio.com", "niio.email")):
        if _NIIO_NOISE.search(text):
            return {"alert": False, "why": "Niio upload or submission receipt", "lines": []}
        if not _NIIO_ENTRY.search(text):
            return None
        names = ["Niio Open Call"]
    elif _host_in(host, ("filmfreeway.com",)):
        if host == "m.filmfreeway.com" or _FESTIVAL_NOISE.search(subject):
            return {"alert": False, "why": "FilmFreeway receipt or marketing", "lines": []}
        if not names and not film:
            return {"alert": False, "why": "FilmFreeway, not about her entries", "lines": []}
    elif _host_in(host, _domain_list("VJH_FESTIVAL_DOMAINS", "delete-tv.com,cadencevideopoetry.org,nwfilmforum.org")):
        pass
    elif not (names and (film or _FESTIVAL_ENTRY.search(text))):
        return None
    result = "looks like NO" if _FESTIVAL_NO.search(text) else "looks like YES 🎉" if _FESTIVAL_YES.search(text) else "news, open it"
    who = ", ".join(names) or host
    hits = [x.strip()[:220] for x in re.split(r"(?<=[.!?])\s+", text)
            if _FESTIVAL_FILM.search(x) or _FESTIVAL_YES.search(x) or _FESTIVAL_NO.search(x)]
    return {"alert": True, "why": "FILM FESTIVAL, " + result + ": " + who, "lines": hits[:4] or [subject], "tag": who}


# 2026-10-27 — dedupe moved from IMAP SEQUENCE numbers to UIDs. A sequence number is a position: archive or
# delete one mail and every later mail renumbers, so a NEW employer mail could land on a number already in
# processed_email_ids.txt and be skipped unread. A UID never changes (keyed with UIDVALIDITY). For INBOX mail
# that arrived BEFORE this cutover, the old sequence key still counts as processed, so the switch does not
# re-alert the last 24 h; nothing after the cutover is ever matched by position.
UID_CUTOVER = datetime(2026, 10, 27, 13, 30, 0)  # UTC; deployed 27 Oct 2026 ~13:31 (last old-code scan 12:39)

# 2026-10-26 — words that make a mail a NEXT STEP, whatever boilerplate it also carries. WON.ai's video-screen
# invitation ("As a next step, this role includes a video screen… will expire 5 days after receiving this
# email") opens with "Thank you for applying", so the orchestrator's auto-reply guard dropped it after the
# classifier had scored it positive 1.0 — no HubSpot note, no Telegram alert, a 5-day clock running unseen.
# Deliberately NOT "next steps": Ashby's plain confirmation says "get back to you with next steps".
NEXT_STEP_SIGNALS = (
    "video screen", "video assessment", "video interview", "one-way interview", "recorded interview",
    "will expire", "expires in", "expire 5 days", "complete the assessment", "take-home", "take home assignment",
    "case study", "schedule a call", "book a time", "pick a time", "interview invitation", "invite you to",
    "we'd like to invite", "would like to invite", "next step is", "as a next step",
)


def _next_step_signal(text):
    """The phrase that makes `text` a next step (video screen, assessment, booking…), or '' when there is none."""
    t = (text or "").lower()
    for p in NEXT_STEP_SIGNALS:
        if p in t:
            return p
    return ""


def _blocked_by_name(from_email):
    """True when a NAMED noise source blocks the sender (Torre, Substack, Boardy, our own domain…), not a generic word."""
    s = (from_email or "").lower()
    if any(x in s for x in BLOCKED_SENDER_EXCEPTIONS):
        return False
    return any(p in s for p in BLOCKED_SENDER_DOMAINS if p not in GENERIC_BLOCK_PATTERNS)


def _sender_is_blocked(from_email):
    """Return True if sender matches the blocklist (platform/newsletter noise). Exceptions first (Turing)."""
    if not from_email:
        return False
    s = from_email.lower()
    if any(x in s for x in BLOCKED_SENDER_EXCEPTIONS):
        return False
    return any(pattern in s for pattern in BLOCKED_SENDER_DOMAINS)


class ResponseType(Enum):
    """Classification of email responses"""
    POSITIVE = "positive"          # Interview request, interest expressed
    INTERVIEW_REQUEST = "interview_request"  # They sent a booking link -- act TODAY
    REJECTION = "rejection"        # "We've decided to move forward with others"
    QUESTION = "question"          # "Can you tell me more about..."
    ACKNOWLEDGMENT = "ack"         # "We received your application"
    SPAM = "spam"                  # Unrelated, marketing, etc.
    UNKNOWN = "unknown"            # Needs manual review
    DATA_BUYER = "data_buyer"      # 9 Dec 2026: a data-buying platform, about AI products or her listing


@dataclass
class DetectedResponse:
    """A detected response from inbox"""
    email_id: str
    from_email: str
    from_name: str
    subject: str
    body_preview: str
    received_at: datetime
    response_type: ResponseType
    confidence: float
    company_name: Optional[str]
    suggested_action: str
    ai_analysis: str
    original_application_id: Optional[int] = None
    booking_link: Optional[str] = None  # scheduling URL, when they sent one


# Keywords that indicate different response types (pre-filter before Claude)
POSITIVE_KEYWORDS = [
    "schedule", "interview", "call", "chat", "meeting", "availability",
    "interested", "move forward", "next steps", "like to speak",
    "when are you free", "calendar", "slot", "time to talk",
    "excited to", "love to connect", "great fit", "impressive"
]

REJECTION_KEYWORDS = [
    "unfortunately", "not moving forward", "other candidates",
    "not a fit", "position has been filled", "decided not to",
    "won't be moving forward", "not proceeding", "regret to inform",
    "not selected", "pursuing other", "competitive pool"
]

ACKNOWLEDGMENT_KEYWORDS = [
    "received your application", "thank you for applying",
    "application has been received", "we'll review", "review your application",
    "received your resume", "under review", "reviewing applications",
    # application auto-replies / prompts — NOT interviews (e.g. Foundever BPO mass mail)
    "complete your application", "complete your profile", "finish your application",
    "thank you for your interest", "thanks for your interest", "application received",
    "we received your application", "your application has been received"
]

# Companies to watch for (from ATS scraper)
WATCHED_COMPANIES = [
    "anthropic", "openai", "deepmind", "xai", "meta", "google",
    "databricks", "scale", "perplexity", "runway", "cursor",
    "vercel", "figma", "stripe", "ramp", "brex", "modal",
    "anyscale", "together", "fireworks", "cohere", "jasper",
    "grammarly", "notion", "linear", "retool", "supabase"
]


class ResponseDetector:
    """
    AI-powered response detection and triage.
    
    Monitors inbox for responses to job applications and classifies them
    using Claude AI for intelligent triage.
    """
    
    def __init__(self):
        """Initialize response detector"""
        self.email_address = os.getenv("ZOHO_EMAIL", "aipa@" "aideazz.xyz")
        self.email_password = os.getenv("ZOHO_APP_PASSWORD")
        self.imap_connection = None
        self.anthropic_client = None
        
        # Track processed emails to avoid duplicates (persisted to disk across cycles)
        self._processed_ids_path = "autonomous_data/processed_email_ids.txt"
        self.processed_email_ids = self._load_processed_ids()
        
        # Load Anthropic for AI classification
        try:
            from anthropic import Anthropic
            api_key = os.getenv("ANTHROPIC_API_KEY")
            if api_key:
                self.anthropic_client = Anthropic(api_key=api_key)
                logger.info(f"✅ Response Detector initialized (v{RESPONSE_DETECTOR_VERSION})")
                logger.info(f"🔖 [FINGERPRINT: 2025-12-22_GENIUS_RESPONSE_DETECTION_DEPLOYED]")
            else:
                logger.warning("⚠️ No Anthropic API key - using keyword-only classification")
        except ImportError:
            logger.warning("⚠️ Anthropic not installed - using keyword-only classification")
        
        logger.info(f"📧 Monitoring: {self.email_address}")
        logger.info(f"👀 Watching for responses from {len(WATCHED_COMPANIES)} target companies")
    
    def _load_processed_ids(self) -> set:
        """Load persisted processed email IDs from disk."""
        import os
        try:
            if os.path.exists(self._processed_ids_path):
                with open(self._processed_ids_path, 'r') as f:
                    # 27 Oct 2026: str, not bytes. Every lookup uses a str key, and b"1206" != "1206", so the
                    # whole file was invisible after each restart and the window was re-judged from scratch.
                    ids = set(line.strip() for line in f if line.strip())
                    logger.info(f"[ResponseDetector] Loaded {len(ids)} processed email IDs from disk")
                    return ids
        except Exception as e:
            logger.warning(f"[ResponseDetector] Could not load processed IDs: {e}")
        return set()

    def _save_processed_ids(self):
        """Persist processed email IDs to disk."""
        try:
            import os
            os.makedirs("autonomous_data", exist_ok=True)
            with open(self._processed_ids_path, 'w') as f:
                for eid in self.processed_email_ids:
                    line = eid.decode() if isinstance(eid, bytes) else str(eid)
                    f.write(line + '\n')
        except Exception as e:
            logger.warning(f"[ResponseDetector] Could not save processed IDs: {e}")

    def _dedupe_key(self, email_id):
        """
        Namespace the processed-id set by mailbox.

        IMAP message ids are sequence numbers scoped to ONE mailbox, so gmail
        id 42 and zoho id 42 are different messages. Before Gmail was added the
        set was global and that was harmless; with two mailboxes it would drop
        real messages as "already seen".

        Zoho keeps the bare id on purpose: autonomous_data/processed_email_ids.txt
        already holds thousands of un-prefixed zoho ids, and re-keying them would
        re-alert Elena for every historical email at once.
        """
        raw = email_id.decode() if isinstance(email_id, bytes) else str(email_id)
        name = getattr(self, "_mailbox_name", "zoho")
        return raw if name == "zoho" else name + ":" + raw

    def _open_mailboxes(self):
        """Open every configured mailbox. Missing password = skipped, not fatal."""
        opened = []
        self.mail_failures = []  # 27 Oct 2026: surfaced to Telegram by the orchestrator, never only logged
        for mb in MAILBOXES:
            pwd = os.getenv(mb["pass_env"], "").strip()
            user = os.getenv(mb["user_env"], mb["default_user"]).strip()
            if not pwd or not user:
                logger.error("[mail] %s not configured - skipping", mb["name"])
                self.mail_failures.append(f"{mb['name']}: no login configured")
                continue
            try:
                conn = imaplib.IMAP4_SSL(mb["host"], mb["port"], timeout=60)  # 16 Oct 2026: never hang the shared loop (bot + CMO)
                conn.login(user, pwd)
                opened.append((mb["name"], conn))
                logger.info("[mail] connected to %s (%s)", mb["name"], user)
            except Exception as e:
                # One dead mailbox must never stop the others being scanned.
                logger.error("[mail] %s connection failed: %s", mb["name"], e)
                self.mail_failures.append(f"{mb['name']}: login failed ({str(e)[:80]})")
        if not opened:
            logger.error("[mail] no mailbox could be opened")
        return opened

    def connect(self) -> bool:
        """Connect to Zoho Mail via IMAP"""
        if not self.email_password:
            logger.error("❌ Cannot connect: No Zoho credentials")
            return False
        
        try:
            self.imap_connection = imaplib.IMAP4_SSL("imappro.zoho.com", 993, timeout=60)
            self.imap_connection.login(self.email_address, self.email_password)
            logger.info("✅ Connected to Zoho Mail for response detection")
            return True
        except Exception as e:
            logger.error(f"❌ IMAP connection failed: {e}")
            return False
    
    def disconnect(self):
        """Close IMAP connection"""
        if self.imap_connection:
            try:
                self.imap_connection.logout()
            except:
                pass
            self.imap_connection = None
    
    def _extract_company_name(self, from_email: str, from_name: str, subject: str) -> Optional[str]:
        """Extract company name from email metadata"""
        # Check email domain
        domain_match = re.search(r"@([a-zA-Z0-9-]+)\.", from_email.lower())
        if domain_match:
            domain = domain_match.group(1)
            for company in WATCHED_COMPANIES:
                if company in domain:
                    return company.capitalize()
        
        # Check from name
        from_lower = from_name.lower()
        for company in WATCHED_COMPANIES:
            if company in from_lower:
                return company.capitalize()
        
        # Check subject
        subject_lower = subject.lower()
        for company in WATCHED_COMPANIES:
            if company in subject_lower:
                return company.capitalize()
        
        # Return domain as company name if nothing matches
        if domain_match:
            return domain_match.group(1).capitalize()
        
        return None
    
    def _keyword_classify(self, subject: str, body: str) -> Tuple[ResponseType, float]:
        """Quick classification using keywords (before Claude)"""
        text = f"{subject} {body}".lower()
        
        # Check acknowledgment / application auto-replies FIRST — "complete your
        # application" / "thank you for applying" are NOT interviews, even if they
        # incidentally contain positive words like "schedule" or "next steps".
        ack_count = sum(1 for kw in ACKNOWLEDGMENT_KEYWORDS if kw in text)
        if ack_count >= 1:
            return ResponseType.ACKNOWLEDGMENT, 0.9

        # Check for rejection signals
        rejection_count = sum(1 for kw in REJECTION_KEYWORDS if kw in text)
        if rejection_count >= 1:
            return ResponseType.REJECTION, 0.8

        # Check for positive signals (only after ruling out auto-reply + rejection)
        positive_count = sum(1 for kw in POSITIVE_KEYWORDS if kw in text)
        if positive_count >= 2:
            return ResponseType.POSITIVE, 0.7
        
        # Check if it's from Greenhouse (verification email, not response)
        if "security code" in text or "verification" in text:
            return ResponseType.SPAM, 0.95  # Not a response, it's verification
        
        return ResponseType.UNKNOWN, 0.3
    
    async def _ai_classify(self, from_name: str, subject: str, body: str) -> Tuple[ResponseType, float, str, str]:
        """
        Use Claude AI for intelligent classification.
        
        Returns: (response_type, confidence, analysis, suggested_action)
        """
        global _anthropic_skip_until
        # 28 Sep 2026: no Anthropic client used to mean "keywords only" — skipping the whole provider
        # chain. Now it only means "skip Claude"; the chain still classifies.
        use_claude = bool(self.anthropic_client) and _time.time() >= _anthropic_skip_until

        try:
            prompt = f"""You are analyzing an email response to a job application. Classify it and provide actionable advice.

FROM: {from_name}
SUBJECT: {subject}
BODY (first 1500 chars):
{body[:1500]}

Classify this email into ONE of these categories:
1. POSITIVE - Interview request, call scheduling, interest expressed, next steps
2. REJECTION - Not moving forward, position filled, pursuing other candidates
3. QUESTION - Asking for more info, clarification, portfolio review
4. ACKNOWLEDGMENT - Just confirming receipt, application under review
5. SPAM - Unrelated, marketing, newsletters, verification codes
6. UNKNOWN - Can't determine

First ask: is this from an employer, a recruiter or a client about PAID WORK for the applicant (a job, a
paid contract, a paid gig)? If not, it is SPAM however warm it sounds: accelerator or program info sessions
and reminders, investor / lender / "capital for your project" offers, partnership or profit-share pitches,
event invitations, sales pitches.

Respond in this exact JSON format:
{{
    "classification": "POSITIVE|REJECTION|QUESTION|ACKNOWLEDGMENT|SPAM|UNKNOWN",
    "confidence": 0.0-1.0,
    "analysis": "Brief explanation of why this classification",
    "suggested_action": "What the applicant should do next",
    "urgency": "HIGH|MEDIUM|LOW|NONE"
}}

Be accurate. POSITIVE means they want to talk. ACKNOWLEDGMENT is just receipt confirmation."""

            if not use_claude:
                raise _ClaudeSkipped()
            response = call_claude_sync(self.anthropic_client,
                model=sonnet_model(),
                max_tokens=500,
                messages=[{"role": "user", "content": prompt}]
            )
            
            result_text = response.content[0].text
            
            result = _parse_classification(result_text)
            if result is None:
                # Say what came back (short, journal only) so a new answer shape is seen, not guessed.
                logger.warning(f"⚠️ Claude answer had no readable classification JSON: {result_text[:120]!r}")
            else:

                classification = result.get("classification", "UNKNOWN").upper()
                confidence = float(result.get("confidence", 0.5))
                analysis = result.get("analysis", "")
                action = result.get("suggested_action", "Review manually")
                
                type_map = {
                    "POSITIVE": ResponseType.POSITIVE,
                    "REJECTION": ResponseType.REJECTION,
                    "QUESTION": ResponseType.QUESTION,
                    "ACKNOWLEDGMENT": ResponseType.ACKNOWLEDGMENT,
                    "SPAM": ResponseType.SPAM,
                    "UNKNOWN": ResponseType.UNKNOWN
                }
                
                return type_map.get(classification, ResponseType.UNKNOWN), confidence, analysis, action
            
        except _ClaudeSkipped:
            pass                                       # cooldown / no key → the chain below
        except Exception as e:
            if "credit balance" in str(e).lower():
                _anthropic_skip_until = _time.time() + _ANTHROPIC_COOLDOWN_S
                logger.warning("⚠️ Anthropic has no credits — skipping Claude for 6h; the provider chain classifies meanwhile")
            else:
                sample = repr(locals().get("result_text", "")[:120])
                logger.warning(f"⚠️ Anthropic classify failed ({str(e)[:70]}); answer {sample}; trying free Groq fallback")

        # FREE fallback: Groq (Llama 3.3 70B) before dumb keyword matching. Anthropic
        # credits can run dry; Groq has a working free tier. Keyword is the LAST resort.
        groq = self._groq_classify(prompt)
        if groq:
            return groq

        # Last resort: keyword classification
        rtype, conf = self._keyword_classify(subject, body)
        return rtype, conf, "Fallback to keyword classification", "Review manually"

    def _groq_classify(self, prompt: str):
        """Classify after Anthropic fails — now the whole chain, not Groq alone.

        Name and return contract kept so the caller is untouched: returns
        (response_type, confidence, analysis, suggested_action) or None, and None
        still means "fall back to keyword classification".

        Order is PROFILE_CLASSIFY (openai → gemini → groq → grok → claude-haiku).
        Groq alone stopped being dependable when its free tier went all-reasoning;
        and note the final Claude leg uses HAIKU while the primary above uses
        SONNET, so a model-specific outage on one does not take out both.
        """
        from ..utils.llm_chain import PROFILE_CLASSIFY, complete
        try:
            text, errors = complete(
                [{"role": "user", "content": prompt}], max_tokens=500, order=PROFILE_CLASSIFY,
            )
            if not text:
                logger.warning("classification chain exhausted: " + "; ".join(errors)[:200])
                return None
            result = _parse_classification(text)
            if result is None:
                return None
            type_map = {
                "POSITIVE": ResponseType.POSITIVE, "REJECTION": ResponseType.REJECTION,
                "QUESTION": ResponseType.QUESTION, "ACKNOWLEDGMENT": ResponseType.ACKNOWLEDGMENT,
                "SPAM": ResponseType.SPAM, "UNKNOWN": ResponseType.UNKNOWN,
            }
            rtype = type_map.get(result.get("classification", "UNKNOWN").upper(), ResponseType.UNKNOWN)
            # Name the provider that actually answered. `errors` holds one entry per
            # provider that failed BEFORE this one, in order, so the winner is the
            # next one along. Logging "Groq" for a Gemini answer is the kind of
            # small lie that wastes an hour when something breaks.
            won = list(PROFILE_CLASSIFY)[len(errors)] if len(errors) < len(PROFILE_CLASSIFY) else "chain"
            logger.info(f"🟢 {won} classification used (Anthropic unavailable, {len(errors)} tier(s) skipped)")
            return (rtype, float(result.get("confidence", 0.5)),
                    f"{won}: " + result.get("analysis", ""), result.get("suggested_action", "Review manually"))
        except Exception as e:
            logger.warning(f"⚠️ classification chain failed: {str(e)[:70]}")
            return None

    def _parse_email(self, msg) -> Tuple[str, str, str, datetime]:
        """Extract email components"""
        # Get subject
        subject = _header_text(msg.get("Subject", ""))

        # Get from
        from_raw = _header_text(msg.get("From", ""))
        from_name = from_raw
        from_email = ""
        email_match = re.search(r'<([^>]+)>', from_raw)
        if email_match:
            from_email = email_match.group(1)
            from_name = from_raw.split('<')[0].strip().strip('"')
        else:
            from_email = from_raw
        
        # Get body
        body = ""
        if msg.is_multipart():
            for part in msg.walk():
                content_type = part.get_content_type()
                if content_type == "text/plain":
                    text = _payload_text(part)
                    if text:
                        body = text
                        break
                elif content_type == "text/html" and not body:
                    html = _payload_text(part)
                    if html:
                        body = re.sub(r'<[^>]+>', ' ', html)  # Strip HTML
        else:
            body = _payload_text(msg)
        
        # Get date
        date_str = msg.get("Date", "")
        try:
            received_at = email.utils.parsedate_to_datetime(date_str)
        except:
            received_at = datetime.now()
        
        return from_name, from_email, subject, body, received_at
    
    async def scan_for_responses(self, hours_back: int = 24) -> List[DetectedResponse]:
        """
        Scan EVERY configured mailbox for responses to job applications.

        Was Zoho-only until 23 Aug 2026. Employers reply wherever the job board
        has her address on file, which for Get on Board / Wellfound / LinkedIn is
        Gmail. One mailbox failing never stops the others.
        """
        opened = self._open_mailboxes()
        if not opened:
            return []

        all_responses: List[DetectedResponse] = []
        try:
            for name, conn in opened:
                self._mailbox_name = name
                self.imap_connection = conn
                try:
                    found = await self._scan_current_mailbox(hours_back)
                    logger.info("[mail] %s: %d response(s)", name, len(found))
                    all_responses.extend(found)
                except Exception as e:
                    logger.error("[mail] %s scan failed: %s", name, e)
                    self.mail_failures.append(f"{name}: scan failed ({str(e)[:80]})")
        finally:
            for _name, conn in opened:
                try:
                    conn.logout()
                except Exception:
                    pass
            self.imap_connection = None
        return all_responses

    async def _scan_current_mailbox(self, hours_back: int = 24) -> List[DetectedResponse]:
        """
        Scan the mailbox currently bound to self.imap_connection.

        This is the original scan body; scan_for_responses now drives it once
        per mailbox.
        """
        if not self.imap_connection:
            if not self.connect():
                return []
        name = getattr(self, "_mailbox_name", "zoho")
        found = []
        for folder in MAILBOX_FOLDERS.get(name, ("INBOX",)):
            try:
                found.extend(await self._scan_folder(folder, hours_back))
            except Exception as e:
                # One unreadable folder never stops the others.
                logger.error("[mail] %s/%s scan failed: %s", name, folder, e)
                getattr(self, "mail_failures", []).append(f"{name}/{folder}: scan failed ({str(e)[:80]})")
        return found

    def _uid_key(self, folder, uidvalidity, uid) -> str:
        """Stable dedupe key: mailbox + folder + UIDVALIDITY + UID. Never a position."""
        name = getattr(self, "_mailbox_name", "zoho")
        # INBOX and the spam folders keep their old tags (keys already on disk); every other folder gets its own
        # name, so two folders can never share a key (9 Dec 2026, Zoho Notification / Newsletter / Archive).
        if folder.upper() == "INBOX":
            tag = "inbox"
        elif "spam" in folder.lower():
            tag = "spam"
        else:
            tag = re.sub(r"[^a-z0-9]+", "-", folder.lower()).strip("-") or "folder"
        v = uidvalidity.decode() if isinstance(uidvalidity, bytes) else str(uidvalidity)
        u = uid.decode() if isinstance(uid, bytes) else str(uid)
        return f"{name}:{tag}:{v}:uid{u}"

    def _seen_before_cutover(self, uid) -> bool:
        """INBOX mail that arrived before UID_CUTOVER and that the old code already handled by sequence key."""
        try:
            status, data = self.imap_connection.uid("FETCH", uid, "(INTERNALDATE)")
            if status != "OK" or not data or not data[0]:
                return False
            head = data[0] if isinstance(data[0], bytes) else data[0][0]
            seq = re.match(rb"\s*(\d+)\s", head)
            when = imaplib.Internaldate2tuple(head)
            if not seq or not when:
                return False
            import time as _time
            arrived = datetime(1970, 1, 1) + timedelta(seconds=_time.mktime(when))  # UTC, naive
            if arrived >= UID_CUTOVER:
                return False
            return self._dedupe_key(seq.group(1)) in self.processed_email_ids
        except Exception:
            return False

    async def _scan_folder(self, folder: str, hours_back: int = 24) -> List[DetectedResponse]:
        """One folder of the current mailbox. READ-ONLY: never sets \\Seen on her mail."""
        name = getattr(self, "_mailbox_name", "zoho")
        logger.info(f"🔍 Scanning {name}/{folder} for responses (last {hours_back} hours)...")

        responses = []

        try:
            # 2026-10-27 — readonly=True + BODY.PEEK[]. The old select("INBOX") + fetch(RFC822) marked every
            # mail in both mailboxes as READ within the hour (14-day audit: 425/425 inbox mails read, 166/166
            # spam mails unread), so Elena opened Gmail and Zoho to find nothing new.
            status, _ = self.imap_connection.select(f'"{folder}"', readonly=True)
            if status != "OK":
                logger.warning("[mail] %s: folder %s not found", name, folder)
                getattr(self, "mail_failures", []).append(f"{name}/{folder}: folder not found")
                return []
            uidvalidity = (self.imap_connection.response("UIDVALIDITY")[1] or [b"0"])[0] or b"0"

            # Search for recent emails
            since_date = (datetime.now() - timedelta(hours=hours_back)).strftime("%d-%b-%Y")
            status, message_ids = self.imap_connection.uid("SEARCH", f'(SINCE "{since_date}")')

            if status != "OK" or not message_ids or not message_ids[0]:
                logger.info(f"📭 No recent emails in {name}/{folder}")
                return []

            email_ids = message_ids[0].split()
            logger.info(f"📧 Found {len(email_ids)} recent emails to analyze in {name}/{folder}")
            # No 50-mail cap any more: a busy day of newsletters pushed older replies past it. A runaway
            # folder is still bounded, and the log says so instead of dropping mail silently.
            if len(email_ids) > 400:
                logger.warning(f"[mail] {name}/{folder}: {len(email_ids)} mails in window, judging newest 400")

            # Process each email (newest first)
            for uid in reversed(email_ids[-400:]):
                key = self._uid_key(folder, uidvalidity, uid)
                email_id = key
                # Skip if already processed
                if key in self.processed_email_ids:
                    continue
                if folder.upper() == "INBOX" and self._seen_before_cutover(uid):
                    self.processed_email_ids.add(key)
                    continue

                try:
                    status, msg_data = self.imap_connection.uid("FETCH", uid, "(BODY.PEEK[])")
                    if status != "OK" or not msg_data or not isinstance(msg_data[0], tuple):
                        continue

                    msg = email.message_from_bytes(msg_data[0][1])
                    from_name, from_email, subject, body, received_at = self._parse_email(msg)

                    # 9 Dec 2026: a data-buying platform is judged by a fixed rule, never by the job classifier
                    # (see DATA BUYERS above). Silent ones cost no model call and are said once in the log.
                    _dv = data_buyer_verdict(from_email, subject, body)
                    if _dv is None:
                        # 10 Dec 2026: a reply she is waiting for (Anthropic support, Explore). Same delivery.
                        _dv = watched_reply_verdict(from_email, from_name, subject, body)
                        if _dv is None:
                            # 12 Dec 2026: an answer from a film festival (FilmFreeway). Same delivery.
                            _dv = festival_reply_verdict(from_email, from_name, subject, body)
                            if _dv is not None and _dv.get("tag"):
                                # One alert per sender + subject: FilmFreeway reuses one subject for every festival,
                                # so name the festival and the hour, or the second answer would be swallowed.
                                subject = f"{subject} [{_dv['tag']}, {received_at:%d %b %H:%M}]"
                        if _dv is not None:
                            _dv["why"] = "📬 " + _dv["why"]
                    if _dv is not None:
                        self.processed_email_ids.add(key)
                        self._save_processed_ids()
                        if received_at < datetime.now(received_at.tzinfo) - timedelta(hours=hours_back):
                            continue
                        if not _dv["alert"]:
                            logger.info("[data-buyer] no alert (%s): %s", _dv["why"], (subject or "")[:80])
                            continue
                        logger.info("[data-buyer] ALERT (%s): %s", _dv["why"], (subject or "")[:80])
                        responses.append(DetectedResponse(
                            email_id=email_id.decode() if isinstance(email_id, bytes) else str(email_id),
                            from_email=from_email, from_name=from_name, subject=subject,
                            body_preview="\n".join(_dv["lines"])[:500], received_at=received_at,
                            response_type=ResponseType.DATA_BUYER, confidence=1.0,
                            company_name=_sender_host(from_email), suggested_action="Open it and decide; nothing was answered.",
                            ai_analysis=_dv["why"],
                        ))
                        continue

                    # Skip Greenhouse verification emails
                    if "security code" in subject.lower() or "greenhouse" in from_email.lower():
                        if "security code" in subject.lower():
                            self.processed_email_ids.add(key)
                            continue

                    # Skip calendar reminders and automated notifications
                    subject_lower = subject.lower()
                    from_lower = from_email.lower()
                    CALENDAR_SKIP = [
                        "reminder:", "calendar invite", "meeting reminder",
                        "event reminder", "you have been invited",
                    ]
                    CALENDAR_SENDERS = ["zohocalendar", "calendar-notification", "noreply@"]
                    person_msg = any(s in from_lower for s in PERSON_MESSAGE_SENDERS)
                    if not person_msg and (any(subject_lower.startswith(s) for s in CALENDAR_SKIP) or
                            any(s in from_lower for s in CALENDAR_SENDERS)):
                        self.processed_email_ids.add(key)
                        self._save_processed_ids()
                        logger.debug(f"[ResponseDetector] Skipping calendar/auto email: {subject[:60]}")
                        continue
                    
                    # Skip if too old
                    if received_at < datetime.now(received_at.tzinfo) - timedelta(hours=hours_back):
                        continue
                    
                    # Extract company name
                    company = self._extract_company_name(from_email, from_name, subject)
                    
                    # AI Classification
                    response_type, confidence, analysis, action = await self._ai_classify(
                        from_name, subject, body
                    )
                    
                    # Skip spam and low-confidence unknowns
                    if response_type == ResponseType.SPAM:
                        self.processed_email_ids.add(key)
                        continue
                    
                    # ── Did they hand her a calendar? ───────────────────────
                    # Deterministic, and deliberately AFTER the spam skip. Cold
                    # sales mail is full of calendly links, so a booking link
                    # must never rescue a message the classifier called spam --
                    # that would flood her and is the same mistake as weakening
                    # the SPAM rule to make a self-test pass. It only upgrades
                    # mail that already cleared the filter.
                    booking_link = extract_booking_link((subject or "") + " " + (body or ""))
                    if looks_like_interview_request(subject, body):
                        if response_type in (ResponseType.POSITIVE,
                                             ResponseType.QUESTION,
                                             ResponseType.ACKNOWLEDGMENT,
                                             ResponseType.UNKNOWN):
                            logger.info(
                                "[interview] upgrading %s -> INTERVIEW_REQUEST for %s%s",
                                response_type.value, company or from_email,
                                " (booking link found)" if booking_link else "",
                            )
                            response_type = ResponseType.INTERVIEW_REQUEST
                            confidence = max(confidence, 0.95 if booking_link else 0.75)
                            action = "BOOK THE CALL - then confirm so the deal moves"

                    # Create response object
                    detected = DetectedResponse(
                        email_id=email_id.decode() if isinstance(email_id, bytes) else str(email_id),
                        from_email=from_email,
                        from_name=from_name,
                        subject=subject,
                        body_preview=body[:500],
                        received_at=received_at,
                        response_type=response_type,
                        confidence=confidence,
                        company_name=company,
                        suggested_action=action,
                        ai_analysis=analysis,
                        booking_link=booking_link
                    )
                    
                    responses.append(detected)
                    self.processed_email_ids.add(key)
                    
                    # Log significant responses
                    if response_type == ResponseType.POSITIVE:
                        logger.info(f"🔥 POSITIVE RESPONSE from {company or from_name}: {subject}")
                    elif response_type == ResponseType.QUESTION:
                        logger.info(f"❓ QUESTION from {company or from_name}: {subject}")
                    elif response_type == ResponseType.REJECTION:
                        logger.info(f"📭 Rejection from {company or from_name}")
                    
                except Exception as e:
                    # 27 Oct 2026: not processed, so it is retried next cycle; and said aloud, never debug-only.
                    logger.warning(f"[mail] could not judge {email_id}: {e}")
                    getattr(self, "mail_failures", []).append(f"{email_id}: could not be judged ({str(e)[:60]}), retrying")
                    continue
            
            # Summary
            positive_count = sum(1 for r in responses if r.response_type == ResponseType.POSITIVE)
            question_count = sum(1 for r in responses if r.response_type == ResponseType.QUESTION)
            rejection_count = sum(1 for r in responses if r.response_type == ResponseType.REJECTION)
            
            logger.info(f"📊 Response scan complete:")
            logger.info(f"   🔥 Positive (interviews): {positive_count}")
            logger.info(f"   ❓ Questions: {question_count}")
            logger.info(f"   📭 Rejections: {rejection_count}")
            
            return responses
            
        except Exception as e:
            logger.error(f"❌ Error scanning inbox: {e}")
            getattr(self, "mail_failures", []).append(f"{getattr(self, '_mailbox_name', '?')}/{folder}: scan crashed ({str(e)[:80]})")
            return responses
    
    async def get_hot_leads(self, hours_back: int = 24) -> List[DetectedResponse]:
        """Get only positive responses and questions (hot leads)"""
        all_responses = await self.scan_for_responses(hours_back)
        return [r for r in all_responses if r.response_type in [ResponseType.POSITIVE, ResponseType.QUESTION]]
    
    def format_alert(self, response: DetectedResponse) -> str:
        """Format a response for Telegram alert"""
        emoji = {
            ResponseType.POSITIVE: "🔥🔥🔥",
            ResponseType.QUESTION: "❓",
            ResponseType.REJECTION: "📭",
            ResponseType.ACKNOWLEDGMENT: "✅",
            ResponseType.UNKNOWN: "❔",
            ResponseType.INTERVIEW_REQUEST: "📅🔥"
        }.get(response.response_type, "📧")
        
        urgency = ""
        if response.response_type == ResponseType.POSITIVE:
            urgency = "\n⚡ URGENT: Respond within 24 hours!"
        
        # An interview request is the only class whose next action is a URL.
        # Booking happens inside the EMPLOYER scheduler, so it leaves no trace
        # in any system here -- on 23 Aug 2026 a real booking produced no invite,
        # no confirmation mail and no calendar entry. Nothing can DETECT that,
        # so the card closes the loop by hand instead of pretending to.
        if response.response_type == ResponseType.INTERVIEW_REQUEST:
            _cal = google_calendar_template_url(
                "Interview - " + (response.company_name or "employer"),
                "Booked via " + (response.booking_link or "their scheduler"),
            )
            _nl = chr(10)
            urgency = _nl.join([
                "",
                "",
                "👉 BOOK IT: " + (response.booking_link or "(link is in the email)"),
                "📅 THEN SAVE THE SLOT: " + _cal,
                "",
                "↩ Reply with the date and time and I will move the deal.",
            ])

        return f"""{emoji} **{response.response_type.value.upper()}** from {response.company_name or 'Unknown'}

**From:** {response.from_name}
**Subject:** {response.subject}

**AI Analysis:** {response.ai_analysis}

**Suggested Action:** {response.suggested_action}{urgency}

**Preview:**
{response.body_preview[:300]}...
"""


# ═══════════════════════════════════════════════════════════════════════════════
# INTEGRATION WITH ORCHESTRATOR
# ═══════════════════════════════════════════════════════════════════════════════

async def check_for_responses_and_alert(telegram_notifier=None) -> List[DetectedResponse]:
    """
    Check for responses and send Telegram alerts for hot leads.
    
    Call this from orchestrator every hour or so.
    """
    detector = ResponseDetector()
    
    try:
        hot_leads = await detector.get_hot_leads(hours_back=24)
        
        # NEW (May 24 2026): always push hot leads to HubSpot, even if telegram_notifier missing.
        # Skip platform notifications / newsletters via _sender_is_blocked() check.
        if hot_leads:
            for lead in hot_leads:
                if _sender_is_blocked(lead.from_email):
                    logger.info(f"[ResponseDetector] Skipping blocked sender: {lead.from_email}")
                    continue
                try:
                    push_response_to_hubspot(lead)
                except Exception as e:
                    logger.warning(f"[ResponseDetector] HubSpot push exception (non-fatal): {e}")

        if hot_leads and telegram_notifier:
            for lead in hot_leads:
                # Skip blocked senders (newsletters / platform notifications) — May 24 2026
                if _sender_is_blocked(lead.from_email):
                    continue
                if lead.response_type == ResponseType.POSITIVE:
                    # HIGH PRIORITY - Interview request!
                    message = f"""🔥🔥🔥 **INTERVIEW REQUEST DETECTED!**

{detector.format_alert(lead)}

⚡ **DROP EVERYTHING AND RESPOND!**"""
                    await telegram_notifier.send_notification(message)
                    
                elif lead.response_type == ResponseType.QUESTION:
                    message = f"""❓ **Question from Recruiter**

{detector.format_alert(lead)}"""
                    await telegram_notifier.send_notification(message)
        
        return hot_leads
        
    finally:
        detector.disconnect()


# ═══════════════════════════════════════════════════════════════════════════════
# DATABASE INTEGRATION (for success prediction)
# ═══════════════════════════════════════════════════════════════════════════════

def _is_business_development_thread(response) -> bool:
    """
    Is this reply part of a SELLING conversation rather than a job application?

    Why this exists (9 Sep 2026): the detector watches ZOHO_EMAIL, and that
    mailbox is not only the job-hunt identity. It is
    also the sender for the licence outreach that sells the eight repositories. So
    when Fermatix AI's business-development lead replied to a LICENCE offer with
    four ownership questions, the detector read it as a recruiter response, opened a
    `[HIRING-VJH-LEAD]` deal named after the licence subject, and drafted a cover
    letter applying "for the role of Non-exclusive training licence". The buyer
    conversation and the job hunt collided in one inbox.

    The guard sits HERE, at the CRM boundary, and deliberately not in the
    classifier. Detection, logging and the Telegram alert are untouched: Elena still
    sees every reply. Only the hiring-deal write is suppressed. That ordering is
    on purpose -- a stricter classifier is how a real interview request went missing
    once already, and a false negative there costs far more than a junk deal does.

    Configure with VJH_BD_DOMAINS (comma-separated). Add a domain whenever a selling
    thread opens with a company that is not an employer.
    """
    raw = os.getenv("VJH_BD_DOMAINS", "fermatix.ai,datavendor.ai")
    domains = {d.strip().lower().lstrip("@") for d in raw.split(",") if d.strip()}
    if not domains:
        return False
    sender = (getattr(response, "from_email", "") or "").lower()
    at = sender.rfind("@")
    if at == -1:
        return False
    host = sender[at + 1:]
    return any(host == d or host.endswith("." + d) for d in domains)


def push_response_to_hubspot(response):
    """
    Update HubSpot deal stage to 'recruiter_responded' for this response.
    Silent failure (logged warning) so a HubSpot blip never breaks detection.
    Added May 24 2026 - closes the inbox-to-CRM loop.
    """
    if _is_business_development_thread(response):
        logger.info(
            "[ResponseDetector->HubSpot] SKIP hiring deal: %s is a business-development "
            "domain (VJH_BD_DOMAINS). This is a selling thread, not an application. "
            "Detection and the Telegram alert still fired.",
            (getattr(response, "from_email", "") or "?").split("@")[-1],
        )
        return
    try:
        import urllib.request
        import urllib.error
        import json as _json
        secret = os.getenv("OUTREACH_SECRET", "").strip()
        if not secret:
            logger.debug("[ResponseDetector->HubSpot] OUTREACH_SECRET not set - skipping HubSpot push")
            return
        base = os.getenv("CTO_AIPA_WEBHOOK_URL", "https://webhook.aideazz.xyz/cto").rstrip("/")
        payload = {
            "source": "response_detector",
            "type": "application",
            "pipeline": "hiring",
            "sourcePrefix": "HIRING-VJH-LEAD",
            "stage": "recruiter_responded",
            "interviewRequest": response.response_type.value == "interview_request",
            "bookingLink": getattr(response, "booking_link", None) or "",
            "jobTitle": (response.subject or "Recruiter response")[:120],
            "company": response.company_name or "Unknown",
            "recruiterEmail": response.from_email or "",
            "recruiterName": response.from_name or "",
            "notes": (
                "RECRUITER RESPONSE DETECTED - " + response.response_type.value + "\n"
                + (("BOOKING LINK: " + response.booking_link + "\n")
                   if getattr(response, "booking_link", None) else "")
                + "Confidence: " + str(round(response.confidence, 2)) + "\n"
                "Subject: " + (response.subject or "") + "\n"
                "AI summary: " + (response.ai_analysis or "")[:300]
            ),
            # An interview request outranks everything else: booking slots
            # genuinely expire, where "we liked your profile" does not.
            "urgency": 5 if response.response_type.value in ("positive", "interview_request") else 3,
        }
        req = urllib.request.Request(
            base + "/api/crm-event",
            data=_json.dumps(payload).encode(),
            headers={
                "Authorization": "Bearer " + secret,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as r:
            body = r.read().decode()[:200]
            logger.info("[ResponseDetector->HubSpot] stage->recruiter_responded for " + str(response.company_name) + ": " + body)
    except urllib.error.HTTPError as e:
        try:
            errbody = e.read().decode()[:200]
        except Exception:
            errbody = ""
        logger.warning("[ResponseDetector->HubSpot] HTTP " + str(e.code) + ": " + errbody)
    except Exception as e:
        logger.warning("[ResponseDetector->HubSpot] push failed (non-fatal): " + str(e))


def data_buyer_already_alerted(response, db_path: str = "autonomous_data/vibejobhunter.db") -> bool:
    """9 Dec 2026: DataVendor writes to BOTH her addresses (Zoho and Gmail), so the same roundup arrives twice
    with two different mail ids. One alert per sender + subject."""
    import sqlite3
    try:
        conn = sqlite3.connect(db_path)
        try:
            row = conn.execute(
                "SELECT 1 FROM detected_responses WHERE response_type = ? AND lower(from_email) = ? AND subject = ? LIMIT 1",
                (ResponseType.DATA_BUYER.value, (response.from_email or "").lower(), response.subject or ""),
            ).fetchone()
        finally:
            conn.close()
        return row is not None
    except Exception:
        return False


def save_response_to_db(response: DetectedResponse, db_path: str = "autonomous_data/vibejobhunter.db"):
    """Save detected response to database for success prediction model"""
    import sqlite3
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Create responses table if not exists
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS detected_responses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email_id TEXT UNIQUE,
                from_email TEXT,
                from_name TEXT,
                subject TEXT,
                body_preview TEXT,
                received_at TIMESTAMP,
                response_type TEXT,
                confidence REAL,
                company_name TEXT,
                ai_analysis TEXT,
                suggested_action TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Insert response
        cursor.execute("""
            INSERT OR IGNORE INTO detected_responses 
            (email_id, from_email, from_name, subject, body_preview, received_at,
             response_type, confidence, company_name, ai_analysis, suggested_action)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            response.email_id,
            response.from_email,
            response.from_name,
            response.subject,
            response.body_preview,
            response.received_at.isoformat() if response.received_at else None,
            response.response_type.value,
            response.confidence,
            response.company_name,
            response.ai_analysis,
            response.suggested_action
        ))
        
        was_new = cursor.rowcount > 0   # INSERT OR IGNORE → 0 when email_id already seen
        conn.commit()
        conn.close()

        if was_new:
            logger.info(f"✅ Saved response to database: {response.company_name} - {response.response_type.value}")
        return was_new

    except Exception as e:
        logger.error(f"❌ Failed to save response to DB: {e}")
        return False


# ═══════════════════════════════════════════════════════════════════════════════
# TEST
# ═══════════════════════════════════════════════════════════════════════════════

async def test_response_detector():
    """Test the response detector"""
    print("\n" + "=" * 60)
    print("🧠 TESTING AI RESPONSE DETECTOR")
    print("=" * 60 + "\n")
    
    detector = ResponseDetector()
    
    if not detector.email_password:
        print("❌ Cannot test: ZOHO_APP_PASSWORD not configured")
        return
    
    print("🔍 Scanning for responses...")
    responses = await detector.scan_for_responses(hours_back=48)
    
    print(f"\n📊 Found {len(responses)} responses:\n")
    
    for r in responses:
        print(f"{'🔥' if r.response_type == ResponseType.POSITIVE else '📧'} {r.response_type.value.upper()}")
        print(f"   From: {r.from_name} ({r.company_name or 'Unknown'})")
        print(f"   Subject: {r.subject}")
        print(f"   Confidence: {r.confidence:.0%}")
        print(f"   Action: {r.suggested_action}")
        print()
    
    detector.disconnect()
    print("✅ Test complete!")


if __name__ == "__main__":
    asyncio.run(test_response_detector())
