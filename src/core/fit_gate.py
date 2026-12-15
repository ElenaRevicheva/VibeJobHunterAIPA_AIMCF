"""
Shared iron-clad fit gate — the single source of truth for "is this role a fit
for Elena?" used by BOTH the SerpAPI/Remotive ingest (serpapi_jobs_ingest.py) and
the LangGraph submit path (nodes.py).

A role only reaches Elena's actionable "I Act TODAY" if it is:
  fully remote  AND  LATAM/Panama-open  AND  AI-augmented-builder shaped
  AND NOT US-only  AND NOT heavy hand-coding (CS-degree / years-of-SWE / leetcode).

Bias is intentionally strict: better to park/drop a good one than promote a bad one.
"""

import os
import re

# ── RESIDENCY ROSTER BEATS THE REGION LABEL (added 2026-07-31) ────────────────
# Elena applied to "AI-Native Agentic Operations Specialist @ Singular Agency"
# and Torre's pre-screening rejected her at step 2 of 3:
#   "This position requires you to be a resident of any of these countries:
#    Guatemala, México, República Dominicana, Salvador, Nicaragua, Puerto Rico,
#    Costa Rica, Honduras, Venezuela, Bolivia, Argentina, Chile, Colombia,
#    Ecuador, Paraguay, Uruguay, Perú, Aruba"
# PANAMA IS NOT ON IT. VJH had that roster all along — it was sitting inside the
# location string it stored — but the string reads
#   "Remote — Worldwide / LATAM (Colombia, Ecuador, Puerto Rico, ...)"
# and the gate matched the "Worldwide / LATAM" LABEL while ignoring the
# parenthesised list. The label is marketing; the roster is the rule. When a
# posting enumerates the countries it hires from, Elena's must be among them.
HOME_COUNTRY = os.getenv("VJH_HOME_COUNTRY", "panama").strip().lower()
_COUNTRY_ROSTER = re.compile(r"\(([^)]{6,})\)")
# If the roster itself says "anywhere", it is a region label, not a restriction.
_OPEN_REGION_TOKENS = ('worldwide', 'anywhere', 'global', 'any country',
                       'latam', 'latin america', 'americas')


# ── TITLE-ONLY LANE CHECK (added 2026-08-04) ─────────────────────────────────
# Used ONLY to decide whether an unjudgeable posting is worth Elena's own 30
# seconds. In 48h the thin-data guard discarded 107 postings and 37 were in her
# lanes — including "Forward Deployed Engineer - AI Solutions Engineering", the
# exact title she applied to elsewhere that week. Silence was the wrong answer;
# the right one is to surface it clearly marked as unverified.
# This is NOT a fit gate. It never promotes anything on its own.
_ON_LANE_TITLE = re.compile(
    # 2026-08-05: leadership and product nouns added. Elena's profile — 7 years
    # C-suite plus twelve shipped AI systems — fits Head of AI / Chief AI Officer
    # / AI Product Manager, and those titles carry no "builder" word at all.
    # 2026-08-18: "assistant" added to the noun group — "AI Executive Assistant" /
    # "AI Personal Assistant" (wealthy-principal / family-office lane) otherwise
    # matched none of the existing nouns and was invisible to this check.
    # 2026-09-16: nouns and phrases for the enriched lanes in src/core/target_lanes.py —
    # designer / evaluator / trainer / tutor / reviewer / advisor / operator, CTO, GTM,
    # AgentOps, technical solutions / account management, and the full GEO/AEO phrasing.
    r"\bai\b.*\b(engineer|developer|architect|specialist|builder|lead|consultant|"
    r"head|chief|director|officer|manager|strategist|owner|assistant|designer|"
    r"evaluator|trainer|tutor|reviewer|advisor|operator|cto)|"
    r"\b(engineer|developer|architect|specialist|builder|lead|head|chief|director|"
    r"officer|manager|assistant|designer|consultant|strategist|cto)\b.*\bai\b|"
    r"chief ai|head of ai|director of ai|vp of ai|ai product (manager|owner)|"
    r"chief of staff|ai proficient assistant|ai-proficient assistant|"
    r"agentic|ai agent|llm|generative ai|genai|"
    r"automation (engineer|specialist|architect|consultant)|"
    r"forward.deployed|solutions (engineer|architect|consultant)|"
    r"technical (solutions|account) manager|fractional cto|"
    r"\bgtm engineer\b|go-to-market engineer|agentops|chatbot designer|"
    r"conversation(al)? designer|"
    r"\bn8n\b|make\.com|zapier|workflow automation|prompt engineer|"
    r"\b(geo|aeo|seo)\b|technical seo|generative engine optimization|"
    r"answer engine optimization|search everywhere optimization|"
    # 2026-09-28: creative AI lane (src/core/target_lanes.py). Producer / filmmaker /
    # technologist count ONLY next to "AI" — a plain "Video Producer" stays off-lane.
    r"creative technologist|creative ai|"
    r"\bai\b.*\b(producer|filmmaker|technologist)\b|\b(producer|filmmaker|technologist)\b.*\bai\b",
    re.IGNORECASE,
)
_OFF_LANE_TITLE = re.compile(
    r"machine learning (engineer|scientist|researcher)|\bml (engineer|scientist)\b|"
    r"research (engineer|scientist)|researcher|data (scientist|analyst)|"
    r"qa automation|test automation|sdet|quality assurance|"
    r"it automation|infrastructure automation|industrial automation|rpa|"
    r"marketing automation|sales automation|"
    r"full[- ]?stack|backend engineer|front[- ]?end engineer|"
    r"senior software engineer|staff (engineer|software)|principal engineer|"
    r"embedded|firmware|business analyst|account executive|recruiter",
    re.IGNORECASE,
)


def location_allows_home(location: str) -> bool:
    """
    GEOGRAPHY ONLY, from the source's structured location field.

    Added 2026-08-05. The unverified path — for postings whose BODY could not be
    read — was skipping iron_clad_fit wholesale, and with it the country check.
    That put "Remote — United States" (Urbane Systems) and "Remote — United
    Kingdom, India" (pubX) in front of Elena. But `location` is published by the
    source as a structured field; it is not parsed out of the prose, so it is
    exactly as trustworthy on a 112-char posting as on a 4,000-char one. There
    was never a reason to skip it.

    Returns True when the location is unknown — never drop on absence of evidence.
    """
    loc = _deaccent((location or "").lower())
    if roster_excludes_home(location):
        return False
    if any(t in loc for t in LATAM_OK):
        return True
    if any(t in loc for t in COUNTRY_LOCK):
        return False
    return True


# ── TIER 3 SEATS AND HANDS-ON SPECIALISTS (added 2026-12-15, Elena's lane decision) ──────────────
# Her words, 15 Dec 2026: "i approve tier 1 and tier 2. plus AI trainer or evaluator gigs - for ex,
# like micro1 - but only when it does not require to be a manual coder or github or hubspot or any
# other manual specialist because my agents implement the work".
# Tier 3 is OUT: engineer / developer seats, solutions architect / solutions engineer / forward
# deployed engineer, head of AI / chief AI officer / CTO / VP, product manager seats.
# Her own ledger (577 decisions, read on Oracle 15 Dec) says the same: she applied to 6% of the
# engineer seats she was shown, 4% of the solutions-architect seats, 0% of head-of-AI / CAIO / CTO,
# and rejected all six "Fractional CTO" titles; in micro1 she turned down "GitHub Specialist" and
# "HubSpot Specialist". 252 of her 412 rejections were Tier 3 seats.
# A TITLE veto, like the engineer and DevOps vetoes in iron_clad_fit, because the paid search often
# sees only a short snippet; a title holds when the description cannot be read.
# Kept on purpose: "AI Workflow Architect" / "Automation Architect" (designing the workflow is
# Tier 1), "Forward Deployed Strategist" (she applied; not an engineer seat), "Product Lead" titles
# her Professional Outlook publishes as hers ("Generative AI Product Lead") — only product MANAGER
# and OWNER seats are out — and "Chief of Staff" (not a chief officer).
# 2026-12-15 (same day, corrected): the first version parked EVERY "engineer" / "developer" title.
# corrects: "engineer/developer seats are parked by title" — was the 15:21 UTC deploy, now only
# STACK-named engineer / developer seats are, because her only two interviews ever came from
# "AI Automation Engineer" postings (both on Get on Board: a practical brief stage in August and an
# interview offered in August) and she applied to an "AI Process Engineer" posting.
# source: review page note claude-best-job-board-20261214-1505, relayed by the review session 15 Dec.
# Her rule: judge what the posting ASKS (years of software engineering or strong Python/TypeScript
# stated = out; building with AI tools / no-code = in), never the word "engineer" in the title. So
# "AI Automation Engineer", "AI Process Engineer", "AI Engineer", "GTM Engineer" go to the judge
# (criterion 3 (iv) reads the posting); only titles her ledger rejects almost always are parked here:
# stack-named and founding engineer / developer seats, solutions architect / engineer and FDE, head of AI / CAIO /
# CTO / VP, product manager. Measured on her 577 decisions (15 Dec): 39 of 43 applications still reach
# her (the 4 parked: 2 product manager, 1 software engineer, 1 forward deployed engineer), 184 of 397
# rejections stopped by title alone.
_STACK = (r"software|backend|back-end|back end|frontend|front-end|front end|full[- ]?stack|"
          r"ml|machine learning|deep learning|data|devops|dev ops|site reliability|sre|platform|"
          r"security|infrastructure|cloud|network|mobile|ios|android|web|python|java|javascript|"
          r"typescript|react|node(?:\.js)?|golang|rust|ruby|php|\.net|c\+\+|embedded|firmware|"
          r"hardware|qa|test|research|computer vision|nlp|blockchain|solidity|game|database")
_TIER3_TITLE = re.compile(
    r"\b(" + _STACK + r")\s+(engineers?|developers?|programmers?)\b|"
    r"\b(mle|swe|sde|programmers?)\b|\bmember of (the )?technical staff\b|"
    r"\bfounding (software |full[- ]?stack |ai |ml )?engineers?\b|"  # 0 applied / 36 rejected
    r"\bforward[- ]deployed (software )?engineers?\b|\bfde\b|\bsales engineers?\b|"
    r"\b(solutions?|software|cloud|data|technical|enterprise|ai|ml|llm|genai|agents?|agentic|"
    r"platform|systems?|infrastructure|integration|presales|pre-sales)\s+architect(ure)?\b|"
    r"\barchitect\s*[,/(-]\s*ai\b|"
    r"\bsolutions? (engineer|engineering|architect)|presales|pre-sales|"
    r"\bhead of (ai|a\.i\.|artificial intelligence|machine learning|engineering|technology|"
    r"development|data|solutions|product)\b(?!\s+(operations|adoption|enablement|implementation|"
    r"automation|transformation|content))|"
    r"\bchief (ai|a\.i\.|artificial intelligence|technology|technical|development|product|data|"
    r"digital|innovation) officer\b|\bchief ai\b|\bcaio\b|(?<![a-z])cto(?![a-z])|\bcpo\b|\btech lead\b|"
    r"\b(vp|svp|evp|vice president)\b|"
    r"\bdirector (of|,)\s*(ai|artificial intelligence|engineering|technology|machine learning|"
    r"data|product)\b|\b(ai|engineering|technology|product) director\b|"
    r"\bengineering (manager|lead|director)\b|"
    r"\bproduct (manager|owner)\b|\bpm\b|\bhead of product\b|"
    # 2026-12-15 (Elena, after "Fractional CISO @ Empirical" reached I Act TODAY: "I'm not a security
    # specialist"): security seats are parked by title like the other seats she ruled out.
    r"\bciso\b|\bchief (information )?security officer\b|\bhead of (information )?security\b|"
    r"\b(cyber ?security|infosec|information security|security|devsecops|secops|appsec|soc)\s+"
    r"(engineer|analyst|officer|architect|specialist|manager|lead|consultant|director|"
    r"administrator|auditor)s?\b|\bpenetration tester\b|\bpen ?tester\b",
    re.IGNORECASE,
)
# The hands-on specialist half of her condition: a title that sells hands on ONE tool. Tool first,
# then the hands-on noun ("HubSpot Specialist", "n8n Expert", "HighLevel (GHL) & AI Automation
# Specialist") — a title that only MENTIONS a tool after the role ("Finance AI Agent Builder
# (Workday ...)", which she applied to) is left to the judge, which reads the whole posting.
_HANDS_ON_TOOL = (r"github|gitlab|hubspot|salesforce|highlevel|\bghl\b|n8n|make\.com|zapier|"
                  r"monday\.com|servicenow|netsuite|airtable|clickup|bubble|webflow|shopify|"
                  r"wordpress|power ?automate|uipath")
_HANDS_ON_SPECIALIST = re.compile(
    # 2026-12-15 corrected: builder / implementer / engineer / architect / consultant left the noun
    # list — "n8n Automation Engineer" is judged on the posting, like her two interview postings.
    r"(" + _HANDS_ON_TOOL + r")[^,|;]{0,40}?\b(specialist|expert|admin|administrator|developer|"
    r"technician)s?\b|"
    # Coding and machine-learning trainer / evaluator gigs: she trains models as a DOMAIN expert
    # (law, executive work, Russian-English), never as a coder. "Machine Learning Trainer" and
    # "AI Software Engineering Domain Expert" are her own micro1 / ledger rejections.
    r"\b(coding|code|programming|python|javascript|typescript|java|golang|rust|c\+\+|sql|"
    r"software|machine learning|ml)\b[^,|;]{0,30}?\b(trainer|tutor|evaluator|rater|annotator|"
    r"reviewer|expert)s?\b|"
    r"\b(trainer|tutor|evaluator|rater|annotator)s?\b[^,|;]{0,40}?\b(coding|programming|"
    r"python|javascript|typescript|java|golang|rust|c\+\+|sql|software)\b",
    re.IGNORECASE,
)


def seat_out_of_lane(title: str) -> str:
    """Why this TITLE is a seat Elena ruled out on 15 Dec 2026, or "" when it is not.
    "Tier 3 seat (...)" or "hands-on specialist (...)", with the words that matched."""
    t = title or ""
    m = _HANDS_ON_SPECIALIST.search(t)
    if m:
        return f"hands-on specialist ({m.group(0).strip()[:40]})"
    m = _TIER3_TITLE.search(t)
    if m:
        return f"Tier 3 seat ({m.group(0).strip()[:40]})"
    return ""


def title_on_lane(title: str) -> bool:
    """True if the TITLE alone puts this role in one of Elena's lanes."""
    t = title or ""
    if _OFF_LANE_TITLE.search(t) or seat_out_of_lane(t):
        return False
    return bool(_ON_LANE_TITLE.search(t))


# ── RESIDENCY STATED IN PROSE, NOT IN THE LOCATION FIELD (added 2026-08-04) ──
# "Product Execution Partner @ Force of Nature" reached "I Act TODAY" with the
# location field reading "Remote — Worldwide / LATAM" — which is what its source
# actually publishes. The real rule was a sentence in the body:
#     "Location: Remote — Uruguay, Colombia, Peru, or Paraguay preferred."
# Panama is not on it. roster_excludes_home() could not fire because there was no
# roster in the location field to read. Same lesson as Singular Agency, one layer
# deeper: the SPECIFIC statement beats the general label, wherever it is written.
#
# Deliberately anchored to residency language. A description that merely mentions
# countries as MARKETS — "retail partners across the US, GCC and UK" — is not a
# hiring restriction and must never be read as one.
_RESIDENCY_ANCHOR = re.compile(
    r"(must be a resident|residents? of|must reside|candidates? must reside|"
    r"eligible to work in|open to candidates?|hiring (?:only )?in|"
    r"location:\s*remote|based in|located in|preferred in|"
    r"candidates? (?:in|from)|physically (?:perform|located|reside))",
    re.IGNORECASE,
)
# Countries seen in these postings. Not exhaustive by design — it only has to be
# good enough to recognise "this sentence enumerates places".
_COUNTRY_WORDS = (
    "panama", "uruguay", "colombia", "peru", "paraguay", "chile", "bolivia",
    "ecuador", "venezuela", "guatemala", "honduras", "nicaragua", "salvador",
    "costa rica", "dominican", "aruba", "mexico", "brazil", "argentina",
    "united states", "usa", "canada", "ukraine", "poland", "portugal", "spain",
    "germany", "france", "india", "philippines", "pakistan", "nigeria", "kenya",
    "south africa", "australia", "israel", "united kingdom", "ireland",
)
# If any of these appear in the same sentence, the enumeration is a REGION that
# includes Panama, not a restriction that excludes her.
_REGION_COVERS_HOME = (
    "worldwide", "anywhere", "global", "any country", "latam", "latin america",
    "central america", "americas", "anywhere in the world",
)


def residency_excludes_home(text: str) -> bool:
    """
    True when the BODY states a residency requirement that names countries and
    Elena's is not among them.
    """
    blob = _deaccent((text or "").lower())
    for m in _RESIDENCY_ANCHOR.finditer(blob):
        window = blob[m.start():m.start() + 220]
        if any(r in window for r in _REGION_COVERS_HOME):
            continue                      # region includes Panama → not a bar
        if _deaccent(HOME_COUNTRY) in window:
            continue                      # explicitly eligible
        named = sum(1 for c in _COUNTRY_WORDS if c in window)
        if named >= 2:                    # an actual roster, not a passing mention
            return True
    return False


# ── RESIDENCY STATED IN PROSE THAT INCLUDES HOME (added 2026-10-29) ──────────
# The mirror of residency_excludes_home(), and the same lesson one more time:
# the SPECIFIC statement beats the general label, wherever it is written.
#
# Scale Army (a Cairo-based nearshore recruiter) publishes every posting on Ashby
# with the location field "Egypt" plus Argentina/Ethiopia/South Africa/Nigeria as
# secondary locations, and opens every body with "This role is open to candidates
# based in LATAM, Africa, and Eastern Europe." Measured 2026-10-29 on all 77 of
# their open roles: 2 passed iron_clad_fit (the two whose FIRST tag happened to be
# a LATAM country) and 75 were parked on COUNTRY_LOCK('egypt') — among them the
# "AI Native Senior SEO & GEO Operator" (published 1 Sep, Elena's own lane, found
# by hand 58 days later) and the "AI Workflow Specialist" a Scale Army recruiter
# had invited her to apply for by email on Aug 14. The Aug 14 analysis read the
# country ROSTER ("Panama really is absent") and never the sentence above it.
#
# Deliberately as narrow as the exclusion rule: the same residency anchors
# ("open to candidates", "based in", "eligible to work in" …) and the same
# 220-char window must name a REGION that covers Panama (or Panama itself).
# A passing "LATAM" in a company blurb does not qualify — that is the 2026-07-31
# StatusNeo failure class, and it stays excluded.
def residency_includes_home(text: str) -> bool:
    """
    True when the BODY states a residency rule in so many words and that rule
    names a region Panama belongs to (or Panama itself).
    """
    blob = _deaccent((text or "").lower())
    for m in _RESIDENCY_ANCHOR.finditer(blob):
        window = blob[m.start():m.start() + 220]
        if any(r in window for r in _REGION_COVERS_HOME):
            return True
        if _deaccent(HOME_COUNTRY) in window:
            return True
    return False


def _deaccent(s: str) -> str:
    """Fold diacritics so 'Panamá' == 'panama' and 'México' == 'mexico'."""
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", s or "")
                   if not unicodedata.combining(c))


def roster_excludes_home(location: str) -> bool:
    """
    True when the location enumerates eligible countries and HOME_COUNTRY is
    absent — i.e. Elena is not allowed to hold this job however "LATAM" it looks.

    Conservative: only a comma-separated list of two or more entries counts as a
    roster, so "Berlin (Remote)" and "Remote (anywhere)" are never treated as one.
    """
    m = _COUNTRY_ROSTER.search(location or "")
    if not m:
        return False
    # Torre writes rosters in Spanish — "México", "Perú", "Panamá". Comparing
    # raw would miss Elena's OWN country on any accented listing and reject a job
    # she is in fact eligible for, so fold diacritics on both sides.
    inner = _deaccent(m.group(1).lower())
    # 2026-08-05: a SINGLE country is still a roster. This previously required two
    # or more comma-separated entries — a rule written to stop "Berlin (Remote)"
    # being misread — and it let three Truelogic roles reach "I Act TODAY" as
    # "Remote — Worldwide / LATAM (Brazil)". One country named is one country
    # meant. The right test is not how MANY entries there are but whether any of
    # them is a country at all, which also handles "(Remote)" and "(anywhere)"
    # correctly without a count.
    if not any(c in inner for c in _COUNTRY_WORDS):
        return False
    if any(tok in inner for tok in _OPEN_REGION_TOKENS):
        return False
    return _deaccent(HOME_COUNTRY) not in inner


LATAM_OK = ('worldwide', 'anywhere', 'global', 'americas', 'latam',
            'latin america', 'central america')
COUNTRY_LOCK = ('brazil', 'usa', 'united states', 'canada', 'germany',
                'united kingdom', 'india', 'australia', 'israel', 'philippines',
                'mexico', 'argentina', 'europe', 'emea', 'apac',
                # 2026-07-30: three jobs reached Elena's "I Act TODAY" with
                # locations she cannot hold — "Remote — Ukraine" (ELVTR),
                # "Remote-UK&I" (Remote.com) and "Berlin (Remote)" (Moss).
                # "united kingdom" never matched "UK&I", and city names were not
                # checked at all, so the LATAM fallback read the description and
                # let them through. Countries + the major hiring cities that
                # imply a country lock:
                # (substring matching — no regex here, so no bare "uk" token:
                #  it would match "Ukraine" and unrelated words alike)
                'ukraine', 'uk&i', 'uk & i', 'uk and ireland', 'ireland',
                'poland', 'portugal', 'spain', 'france', 'netherlands', 'romania',
                'serbia', 'turkey', 'egypt', 'nigeria', 'kenya', 'south africa',
                'pakistan', 'bangladesh', 'indonesia', 'vietnam', 'singapore',
                'japan', 'china', 'korea', 'new zealand',
                'berlin', 'london', 'dublin', 'amsterdam', 'paris', 'madrid',
                'barcelona', 'lisbon', 'warsaw', 'kyiv', 'kiev', 'tel aviv',
                'bengaluru', 'bangalore', 'gurugram', 'mumbai', 'manila',
                'toronto', 'vancouver', 'sydney', 'melbourne', 'tokyo')

# Panama is UTC-5 year-round, overlapping US Eastern (UTC-5 EST/UTC-4 EDT) and
# Central (UTC-6 CST/UTC-5 CDT) time. A job stating these hours without ever
# saying "LATAM"/"worldwide" was invisible to the LATAM_OK fallback below.
# Word-boundary regex only — bare substrings like "et"/"ct" match too many
# unrelated words ("market", "internet", "select") if checked without \b.
_TZ_COMPATIBLE_PATTERNS = tuple(re.compile(p) for p in (
    r'eastern time', r'eastern standard time', r'eastern daylight time',
    r'central time', r'central standard time', r'central daylight time',
    r'utc-5', r'utc-4', r'gmt-5', r'gmt-4',
    r'\bet\b', r'\bct\b', r'\best\b', r'\bedt\b', r'\bcst\b', r'\bcdt\b',
))

# 2026-08-18: "Chief of Staff @ Pets Table" (Torre.ai) states its timezone bar
# as a RANGE — "specific timezone required: GMT-09:00 to GMT-01:00" — and never
# once writes "gmt-5"/"utc-5" literally, so _TZ_COMPATIBLE_PATTERNS above (exact
# literals only) can't see that Panama (UTC-5) sits inside GMT-9..GMT-1. Same
# failure shape as the earlier "UK&I" / "Berlin (Remote)" misses: matching
# literal strings against a phrasing the source didn't happen to use.
_TZ_RANGE_PATTERN = re.compile(
    r'(?:gmt|utc)\s*([+-]\d{1,2})(?::00)?\s*(?:to|through|[-–—]|and)\s*'
    r'(?:gmt|utc)\s*([+-]\d{1,2})(?::00)?',
    re.IGNORECASE,
)


def _tz_range_covers_panama(text: str) -> bool:
    """True if a stated GMT/UTC offset RANGE includes Panama's UTC-5, even when
    -5 is never written literally (only the range bounds are)."""
    for m in _TZ_RANGE_PATTERN.finditer(text or ""):
        try:
            lo, hi = int(m.group(1)), int(m.group(2))
        except ValueError:
            continue
        if min(lo, hi) <= -5 <= max(lo, hi):
            return True
    return False

# GEO/AEO/Tech-SEO is one of Elena's explicit target lanes (July 9 2026) — it IS
# AI-augmented work (AI-crawler visibility, generative/answer-engine optimization)
# but shares no keyword with the ai_aug tuple below. \b-bounded so "seoul" /
# "archaeology" can't substring-match.
_SEO_AEO_PATTERNS = tuple(re.compile(p) for p in (
    r'\bseo\b', r'\baeo\b', r'\bgeo\b',
    r'search engine optimization', r'answer engine optimization',
    r'generative engine optimization', r'search everywhere optimization',
))


# A location a SOURCE ADAPTER wrote, not one the employer stated (2026-09-28). Torre returns an
# empty `locations` list for many postings and job_monitor labels them "Remote — LATAM / Americas"
# so the gates do not drop them. The gates may keep treating that as open — silence is open to
# her. Nothing may read it as the employer PROMISING LATAM: the judge's overrule did, and released
# Plain Concepts (Brazil/Portugal), Ruby Labs (Canada/UK/US) and SPACE44 (EU) on VJH's own label.
SOURCE_DEFAULT_MARK = "employer stated no location"
_LEGACY_SOURCE_DEFAULTS = ("remote — latam / americas",)


def is_source_default_location(location: str) -> bool:
    loc = (location or "").strip().lower()
    return SOURCE_DEFAULT_MARK in loc or loc in _LEGACY_SOURCE_DEFAULTS


# Moved out of iron_clad_fit unchanged (2026-09-28) so the judge's location overrule can use the
# SAME reading instead of a weaker copy of it.
_US_ONLY_PHRASES = (
    'us only', 'u.s. only', 'united states only', 'us-based only', 'usa only',
    'must be based in the us', 'must be located in the united states',
    'authorized to work in the us', 'eligible to work in the us',
    'us-remote', 'us remote', 'remote - united states', 'remote, united states',
    'remote (us', 'remote, us')


def _tz_range_excludes_panama(text: str) -> bool:
    """True if the text STATES a GMT/UTC offset range and no stated range includes UTC-5."""
    ranges = [m for m in _TZ_RANGE_PATTERN.finditer(text or "")]
    return bool(ranges) and not _tz_range_covers_panama(text)


def location_excludes_her(title: str, location: str, desc: str) -> bool:
    """True when the posting STATES a location she cannot hold, read the way iron_clad_fit reads it:
    a residency roster, a US-only phrase, a time-zone range without UTC-5, or a single-country lock
    in the location field. Silence is never exclusion.

    Added 2026-09-28 after the replay on REAL postings showed the judge's LATAM overrule releasing
    correct vetoes: "U.S. only" (Tech9), "Brazil and Portugal" (Plain Concepts) and "GMT-08:00 to
    GMT-06:00" (Xadel) — the overrule saw the word LATAM and never asked what the posting stated."""
    loc = (location or '').lower()
    blob = f"{(title or '').lower()} {loc} {(desc or '').lower()}"
    if roster_excludes_home(location or '') or roster_excludes_home(title or '') \
            or residency_excludes_home((desc or '').lower()):
        return True
    if any(k in blob for k in _US_ONLY_PHRASES) or _tz_range_excludes_panama(blob):
        return True
    if residency_includes_home(desc or ''):
        return False   # 2026-10-29: the SAME reading as iron_clad_fit — the body sentence outranks the tag
    return any(t in loc for t in COUNTRY_LOCK) and not any(t in loc for t in LATAM_OK)


# ── ELENA'S QUALIFICATION TEST (added 2026-09-28) ─────────────────────────────
# "Could I perform this job exceptionally well with AIPA / Claude / Cursor as my operating
# environment? If the employer's answer is 'no, we need to know you could do all of this
# yourself without AI' → reject immediately."  Elena + her AI environment are one operating
# unit; a job that bans the environment bans the unit.
#
# Only a STATED ban counts, on the WORK or on the HIRING TEST. A request that the application
# answers be written without AI is about the form, not the job, and is not a veto here.
_AI = r"\b(ai|chatgpt|copilot|claude|gemini|llms?|generative ai)\b"
_AI_LIST = rf"{_AI}(\s*(,|/|\bor\b|\band\b)\s*{_AI})*"      # "ChatGPT or Copilot", "AI/LLM"
_NO_AI_PATTERNS = tuple(re.compile(p, re.I) for p in (
    rf"{_AI_LIST}(\s+coding)?\s+(tools?|assistants?|assistance|use|usage)"
    r"\s+(is|are)\s+(not\s+(allowed|permitted)|(strictly\s+)?(prohibited|forbidden|banned))",
    rf"\b(use|using)\s+(of\s+)?{_AI_LIST}(\s+(coding\s+)?tools?)?"
    r"\s+(is\s+|are\s+)?(not\s+(allowed|permitted)|(strictly\s+)?(prohibited|forbidden|banned))",
    rf"\bwithout\s+(the\s+)?(use|help|aid|assistance)\s+of\s+{_AI_LIST}",
    rf"\bwithout\s+(any\s+)?{_AI_LIST}(\s+coding)?\s+(tools?|assistance|assistants?|help)\b",
    rf"\bno\s+{_AI_LIST}(\s+coding)?\s+(tools?|assistance|assistants?)\s+(are\s+|is\s+)?(allowed|permitted)\b",
))
_APPLICATION_ONLY = re.compile(r"\b(application|cover letter|essay|responses?|answers?)\b", re.I)
_ABOUT_THE_JOB = re.compile(
    r"\b(assessment|test|interview|exercise|challenge|take-home|task|work|job|role|day-to-day|"
    r"production|coding|code|deliverables?)\b", re.I)


def no_ai_allowed(text: str) -> bool:
    """True when the listing STATES that AI may not be used in the work or in the hiring test."""
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text or ""):
        if not any(p.search(sentence) for p in _NO_AI_PATTERNS):
            continue
        if _APPLICATION_ONLY.search(sentence) and not _ABOUT_THE_JOB.search(sentence):
            continue          # "write your application answers without AI" — the form, not the job
        return True
    return False


def iron_clad_fit(title: str, location: str, desc: str, *, seat_check: bool = True) -> bool:
    """seat_check=False skips ONLY the 15 Dec 2026 Tier 3 / hands-on-specialist title veto. The paid
    search uses it once, for its client-lead door: a company hiring a Head of AI or a fractional CTO
    is no job for her (Tier 3) but may still need her as a fractional consultant (Tier 1)."""
    if seat_check and seat_out_of_lane(title):
        return False
    title_l, loc, desc_l = (title or '').lower(), (location or '').lower(), (desc or '').lower()
    blob = f"{title_l} {loc} {desc_l}"

    remote = any(k in blob for k in (
        'remote', 'work from anywhere', 'work from home', 'distributed team', 'fully remote'))

    # LATAM/Panama eligibility: TRUST the structured region tag when present. A
    # specific non-Panama country tag (Brazil-only, USA-only) is authoritative and
    # parks the job even if the description name-drops "Americas". Only fall back to
    # description keywords when there is no clean region tag (e.g. Google Jobs).
    # An explicit residency roster OUTRANKS the region label in front of it —
    # "Worldwide / LATAM (Colombia, Ecuador, ...)" means those countries, not LATAM.
    # A residency roster — in the location field OR in the body — outranks any
    # region label. "Remote — Worldwide / LATAM" is what the board publishes;
    # "Uruguay, Colombia, Peru, or Paraguay" is what the employer means.
    if roster_excludes_home(loc) or residency_excludes_home(desc_l):
        latam = False
    elif residency_includes_home(desc_l):
        # 2026-10-29: "open to candidates based in LATAM …" in the body outranks a
        # COUNTRY_LOCK tag that is really the recruiter's own address (Scale Army:
        # "Egypt"). Exclusions above still win — a roster without Panama parks it.
        latam = True
    elif any(t in loc for t in LATAM_OK):
        latam = True
    elif any(t in loc for t in COUNTRY_LOCK):
        latam = False
    else:
        # The DESCRIPTION fallback must be stricter than the LOCATION test.
        # "Global" in a location field means the hiring region. In prose it almost
        # always describes the EMPLOYER: StatusNeo's blurb — "a global digital
        # transformation and product engineering company" — matched bare 'global'
        # and its India-centric AI Engineer role was read as LATAM-open (2026-07-31).
        # Same failure class as bare "agents": a word about the company scoring as
        # a fact about the job. Here the phrase must be about WHERE YOU MAY LIVE.
        latam = (
            any(t in desc_l for t in (
                'latam', 'latin america', 'central america', 'south america',
                'work from anywhere', 'from anywhere in the world', 'anywhere in the world',
                'globally distributed', 'hire globally', 'hiring globally',
                'remote worldwide', 'worldwide remote', 'fully remote worldwide',
                'any country', 'any time zone', 'any timezone', 'location independent',
                'open to candidates anywhere', 'candidates from any',
            ))
            or any(p.search(blob) for p in _TZ_COMPATIBLE_PATTERNS)
            or _tz_range_covers_panama(blob)
        )

    us_only = any(k in blob for k in _US_ONLY_PHRASES)

    ai_aug = any(k in blob for k in (
        'no-code', 'no code', 'low-code', 'low code', 'prompt', 'ai-augment', 'ai augment',
        'ai tools', 'ai agent', 'automation', 'claude', 'cursor', 'copilot', 'gpt', 'llm',
        'non-technical',
        # AI-role titles ARE AI-augmented work — bare "AI Engineer" matched NONE of the above
        # and failed iron-clad despite being Elena's #1 target. (Same class of bug as the gate.)
        'ai engineer', 'ai developer', 'ai architect', 'ai/ml', 'ai solution', 'ai system',
        'ai lead', 'ai specialist', 'ai product', 'ai ops', 'machine learning', 'ml engineer',
        'artificial intelligence', 'generative ai', 'genai', 'agentic', 'rag', 'nlp', 'deep learning',
        'product builder',
        # 2026-09-16: AI product / consulting / leadership / evaluation lanes
        # (src/core/target_lanes.py) — "Chief AI Officer" matched none of the above.
        'ai program', 'ai project', 'ai delivery', 'ai implementation', 'ai transformation',
        'ai adoption', 'ai enablement', 'ai strategy', 'ai governance', 'ai consult',
        'chief ai', 'head of ai', 'vp of ai', 'director of ai', 'ai deployment',
        'ai evaluation', 'llm evaluat', 'ai trainer', 'ai tutor', 'red team',
        'conversational ai', 'chatbot', 'agentops', 'gtm engineer',
        # 2026-09-28: creative AI lane. A real "AI Video Producer" posting says "generative
        # video models" and "AI video tools" and matched NONE of the above — caught by a live
        # probe on Oracle, not by the lane eval, whose neutral text carries "Claude, Cursor".
        # Ambiguous tool names (runway, flux, sora, veo) are deliberately left out.
        'creative technologist', 'creative ai', 'ai video', 'ai film', 'ai producer',
        'ai creative', 'genai production', 'generative video', 'generative image',
        'generative media', 'text-to-video', 'text-to-image', 'image generation',
        'video generation', 'ai-generated', 'ai generated', 'midjourney',
        'stable diffusion', 'comfyui', 'kling',
        # 2026-09-28: an employer that works AI-native is working the way she does.
        'ai-native', 'ai native', 'ai-first')) or any(p.search(blob) for p in _SEO_AEO_PATTERNS)

    # 2026-12-14: "Use AI constantly, to take on more than one person could" (a Chief of Staff
    # listing at an AI start-up) matched none of the phrases above, so the job never reached the judge.
    # The plain word AI counts when it is in the title or is used three times or more; the judge decides the rest.
    if not ai_aug:
        ai_aug = bool(re.search(r"\bAI\b", title or "")) or len(re.findall(r"\bAI\b", desc or "")) >= 3

    # Strip NEGATED mentions first, so "no CS degree required" / "no leetcode"
    # don't falsely trip the heavy-coding exclusion — those are a GOOD sign.
    heavy_blob = blob
    for neg in ('no cs degree', 'no computer science degree', 'without a cs degree',
                'without cs degree', 'no degree required', 'degree not required',
                'no leetcode', 'without leetcode', 'no coding required',
                'no prior coding', 'no engineering degree'):
        heavy_blob = heavy_blob.replace(neg, ' ')
    # DEGREE DEMANDS ARE WRITTEN IN MANY WORD ORDERS (fixed 2026-08-05).
    # The substring list below only caught "computer science degree". Nortal wrote
    # "Bachelor's Degree in Computer Science, Engineering, or a related field" —
    # same requirement, different order, so it sailed through. Same failure class
    # as "united kingdom" never matching "UK&I": matching literal strings against
    # natural language. Softened requirements ("or equivalent experience",
    # "preferred but not required") are deliberately NOT treated as a hard bar.
    _soft = any(s in heavy_blob for s in (
        'or equivalent experience', 'or equivalent practical', 'equivalent experience',
        'preferred but not required', 'nice to have', 'or relevant experience',
        'degree preferred', 'or comparable experience'))
    degree_demanded = bool(re.search(
        r"(computer science|comp\s?sci|engineering)\s+degree|"
        r"degree\s+(?:in|of)\s+(?:computer science|comp\s?sci|software engineering)|"
        r"(?:bachelor|master|bsc|msc|b\.?s\.?|m\.?s\.?)[^.;\n]{0,60}?\bin\b[^.;\n]{0,60}?"
        r"(?:computer science|comp\s?sci|software engineering)",
        heavy_blob)) and not _soft

    # Degree phrases moved under `degree_demanded` (2026-08-05) so that a SOFTENED
    # requirement stops being a hard bar. "Degree in Computer Science OR EQUIVALENT
    # EXPERIENCE" and "CS degree preferred but not required" were both rejecting
    # jobs Elena is explicitly qualified for — equivalent experience is exactly
    # what twelve shipped systems are. The hard demands below still reject.
    degree_demanded = degree_demanded or (not _soft and any(k in heavy_blob for k in (
        'computer science degree', 'cs degree',
        # 2026-07-31: the StatusNeo posting demanded "Bachelor's or Master's degree
        # in Computer Science" and "5+ years of software engineering experience" —
        # neither phrasing matched. The list only knew the words in the OTHER order.
        'degree in computer science', 'degree in engineering', 'bachelor’s or master',
        "bachelor's or master", 'bachelor degree', "bachelor's degree", 'bachelors degree',
        "master's degree", 'masters degree', 'b.tech', 'b.e./b.tech')))

    heavy = degree_demanded or any(k in heavy_blob for k in (
        'leetcode', 'system design interview',
        'years of software engineering experience', 'years of professional experience in software',
        'years of hands-on software', 'years of backend', 'years of full-stack',
        'strong coding', 'strong programming', 'algorithms and data structures',
        'years of software engineering', 'years of professional software',
        'years writing production code',
        # title-level heavy-coding roles — not AI-augmented-builder shaped
        'staff engineer', 'staff product engineer', 'staff software', 'principal engineer',
        'senior software engineer', 'backend engineer', 'frontend engineer',
        'full stack', 'full-stack', 'fullstack'))
    # 2026-10-18: "5+ years in software or integration engineering" (Niuro Forward Deployed Engineer, which
    # Elena rejected 17 Oct) matched none of the phrases above — they all say "years OF …". A word order needs a
    # pattern, not a substring, so this is its own search. It does not match "years in software sales and
    # business development". It is BROADER than the Niuro wording: any "N years (of experience) in software
    # development / engineering" is heavy, even "2+ years" and even when "or technical consulting" follows —
    # so such a posting is parked on the feed and dropped on the LangGraph path (a gate NO there has no
    # BORDERLINE alert). Pending Elena's yes; if she says no, narrow it to the "in software or <word>
    # engineering" form. Measured on the 297 recorded postings: 3 hits — HireHawk and Niuro FDE (both
    # rejected by her, the only two decisions it flips) and one undecided Niuro role the gate already parked;
    # 0 of the postings she applied to or sent (47 postings / 48 ledger decisions, two counts).
    heavy = heavy or bool(re.search(
        r"years?\s+(?:of\s+experience\s+)?in\s+software(?:\s+or\s+\w+)?\s+(?:engineering|development)\b",
        heavy_blob, re.I))

    # ── WRONG KIND OF "AUTOMATION" (added 2026-07-30) ────────────────────────
    # Broadening the search terms to Elena's AI-automation lane also pulled in
    # QA/test automation, IT/infrastructure automation and industrial automation —
    # all of which contain "automation engineer" and none of which she wants. Real
    # leak, seen the same day: "Senior QA Automation Engineer @ Coderoad" and
    # "(1515) QA Automation Engineer" landed in HubSpot "🔥 I Act TODAY" via the
    # SerpAPI path, which has no LLM judge behind it. Title-level check only, so a
    # genuine AI-automation role that merely mentions testing is unaffected.
    title_l = (title or '').lower()
    wrong_automation = any(k in title_l for k in (
        'qa automation', 'automation qa', 'test automation', 'automation test',
        'sdet', 'quality assurance', 'quality engineer',
        'it automation', 'infrastructure automation', 'network automation',
        'industrial automation', 'plc', 'robotics automation', 'rpa developer',
        'marketing automation', 'sales automation',
        # 2026-08-05: "(1522) Senior DevOps Engineer @ Nortal" reached "I Act
        # TODAY" — CS degree + 5 yrs DevOps + Terraform/Jenkins/Kubernetes. It
        # only got in because the SerpAPI path judges a short Google snippet
        # that omitted the requirements, and no list vetoed the TITLE. Ops and
        # infrastructure engineering is not one of Elena's lanes at any level,
        # and a title veto holds even when the description is unreadable.
        'devops', 'dev ops', 'sre', 'site reliability', 'platform engineer',
        'infrastructure engineer', 'cloud engineer', 'systems administrator',
        'sysadmin', 'network engineer', 'database administrator',
        'security engineer', 'release engineer'))

    # ── GENERIC AI-ENGINEER TITLES (added 2026-09-20) ────────────────────────
    # Elena's instruction, backed by her own labels: 22 of the 35 ACT-TODAY deals were
    # engineer-titled, they were 7 of her 12 negatives and only 2 of her 12 positives, and
    # every recorded reason was the same — "5-8 years", "4+ years ... MLOps", "8+ years",
    # "Senior-level backend software development, Node.js, TypeScript, AWS, CI/CD".
    #
    # The `heavy` list above already rejects those phrases, and they still got through: the
    # search path judges a short snippet that omits the requirements. So this is a TITLE veto,
    # for the same reason the DevOps titles above are — it holds when the description is
    # unreadable. Kept deliberately: AI Automation / Solutions / Integration Engineer and
    # Forward Deployed Engineer, none of which contain the vetoed substrings.
    # Hand-coding seats. Nothing rescues these — "Forward Deployed SOFTWARE Engineer" is a
    # software engineer wearing a deployment label, and Machine Learning / Data / Research
    # Engineer are not her lanes at any seniority.
    hard_swe = any(k in title_l for k in (
        'software engineer', 'machine learning engineer', 'ml engineer', 'ai/ml engineer',
        'data engineer', 'research engineer', 'founding engineer'))

    # Titles that read engineer-ish but ARE her shape, or are leadership over engineers rather
    # than an engineering seat. Both were killed by a naive substring veto on first test:
    # "Forward-Deployed AI Engineer" (a title this lane deliberately keeps) and
    # "Senior Manager, AI Engineering" (a management role) both contain "ai engineer".
    engineer_ok = (not hard_swe) and (
        any(k in title_l for k in ('automation engineer', 'solutions engineer',
                                   'integration engineer', 'forward deployed', 'forward-deployed',
                                   # 2026-09-28: creative AI lane — directing generative models
                                   # is the craft, not a hand-coding seat.
                                   'creative ai engineer', 'creative technologist'))
        or ('engineering' in title_l and any(k in title_l for k in (
            'manager', 'director', 'head of', 'vp ', 'vice president', 'chief'))))

    swe_titled = hard_swe or ((not engineer_ok) and any(k in title_l for k in (
        'ai engineer', 'ai agents engineer', 'gen ai engineer', 'genai engineer',
        'llm engineer')))

    return (remote and latam and ai_aug
            and not us_only and not heavy and not wrong_automation and not swe_titled
            and not no_ai_allowed(desc))
