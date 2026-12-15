"""
Every layer must agree on Elena's target lanes (2026-09-16).

Why this file exists: "AI Product Manager" was opened in the career gate, the fit
gate, the searches and the config on 2026-08-05, and never reached the LLM judge or
the AI scoring prompt. Those jobs scored 85-100 and were then vetoed as "not a
hands-on builder". A lane defined in seven places drifts; this suite pushes every
title in src/core/target_lanes.py through every layer, so a missed layer fails here
instead of silently in production.

Deterministic: no network, no LLM calls.
"""

import importlib.util
import re
import inspect
from pathlib import Path

import pytest

from src.core import target_lanes
from src.core import llm_judge
from src.core.fit_gate import iron_clad_fit, title_on_lane
from src.autonomous.job_gate import JobGate

ROOT = Path(__file__).resolve().parents[1]

LOCATION = "Remote — Worldwide / LATAM"
# Carries AI-augmented signals (Claude, Cursor, GPT, no-code) but none of the gate's
# include phrases, so a title passes only on its own merits.
NEUTRAL_DESC = (
    "Fully remote role, open to candidates anywhere in Latin America. You will work "
    "with Claude, Cursor and GPT and no-code automation to deliver outcomes for founders."
)

TITLES = list(target_lanes.all_titles())


def test_registry_is_rich_and_unique():
    # Floor lowered 100 -> 95 on 2026-09-20. The builder lane lost 8 generic engineer titles
    # on Elena's instruction (they were 62% of the ACT-TODAY queue but 58% of her rejections
    # and 17% of her positives); 4 titles traceable to actual positives were added back, so
    # the registry sits at 96. The guard still catches a real gutting - it is not there to
    # stop a deliberate, measured cut, and padding it with invented titles to clear 100 would
    # defeat the point of the registry.
    # 2026-12-15 (Elena's lane decision): the Tier 3 seats left the registry (product manager, solutions
    # architect, head of AI / CAIO / CTO / VP, every engineer title) and the Tier 1, trainer and
    # applied-to titles came in; the registry sits at 100 again.
    assert len(TITLES) >= 95
    lowered = [t.lower() for t in TITLES]
    assert len(lowered) == len(set(lowered)), "duplicate lane titles"
    for must in ("AI Implementation Lead", "AI Strategist", "AI Automation Specialist",
                 "AI Operations Lead", "AI Systems Consultant", "AI-Proficient Executive Assistant",
                 "AI Trainer, Legal Domain Expert"):
        assert must in TITLES
    for gone in ("Chief AI Officer", "AI Product Manager", "AI Solutions Architect", "Head of AI",
                 "Forward Deployed Engineer", "Fractional CTO, AI"):
        assert gone not in TITLES, gone


# 2026-12-15 — Elena: "i approve tier 1 and tier 2. plus AI trainer or evaluator gigs - for ex, like
# micro1 - but only when it does not require to be a manual coder or github or hubspot or any other
# manual specialist because my agents implement the work". No lane title may be a seat the title veto
# parks, and these real titles from her own ledger must be parked by title alone.
@pytest.mark.parametrize("title", TITLES)
def test_no_lane_title_is_a_ruled_out_seat(title):
    from src.core.fit_gate import seat_out_of_lane
    assert seat_out_of_lane(title) == "", title


@pytest.mark.parametrize("title", [
    "Founding Engineer", "Senior Software Engineer, AI", "Python Developer", "Full-Stack Engineer",
    "Senior Forward Deployed Engineer", "AI Solutions Architect", "Solution Architect (AI/LLM Inference)",
    "Agentic AI Architect", "Senior Solutions Engineer", "Head of AI", "Chief AI Officer",
    "Fractional Chief AI Officer / AI Strategy Leader (Advisor Network)", "Fractional CTO_Travel Tech Start-Up",
    "Remote Fractional CTO AI SaaS & Cloud Scale", "Vice President of AI — Founding Leadership Role",
    "AI Product Manager", "Senior PM, AI Agents", "Product Owner, AI Agents and Platform",
    "GitHub Specialist", "HubSpot Specialist", "🚀 HighLevel (GHL) & AI Automation Specialist",
    "Machine Learning Trainer",
    "AI Software Engineering Domain Expert", "Python Coding Expert for AI Training",
    "Chief Development Officer", "Head of Development - AI Delivery", "AI Tech Lead - Founding Team"])
def test_ruled_out_seats_are_parked_by_title(title):
    assert not iron_clad_fit(title, LOCATION, NEUTRAL_DESC), title
    assert not title_on_lane(title), title


@pytest.mark.parametrize("title", [
    "Forward Deployed Strategist", "AI Workflow Architect", "Chief of Staff to CEO (LatAm), AI",
    "Finance AI Agent Builder (Workday Adaptive Planning, Workflow Automation)",
    "Head of AI Operations", "Generative AI Product Lead", "Russian Bilingual Expert",
    "Sr. Technical Account Manager", "AI Deployment Specialist (EMEA & LATAM)"])
def test_her_shapes_are_not_mistaken_for_ruled_out_seats(title):
    from src.core.fit_gate import seat_out_of_lane
    assert seat_out_of_lane(title) == "", title


# 2026-12-15 (corrected the same day): her ONLY two interviews came from "AI Automation Engineer"
# postings and she applied to an "AI Process Engineer" posting.
# The word "engineer" decides nothing: these titles reach the judge, which reads what the posting asks
# (criterion 3 (iv)). source: review page note claude-best-job-board-20261214-1505.
@pytest.mark.parametrize("title", [
    "AI Automation Engineer", "AI Process Engineer", "N8N Automation Engineer", "Senior AI Engineer",
    "Growth Automation Engineer", "GTM Engineer / AI Engineer", "Forward Deployed AI Engineer",
    "Airtable/Zapier Automation Consultant (Contractor)"])
def test_engineer_titles_she_applied_to_reach_the_judge(title):
    from src.core.fit_gate import seat_out_of_lane
    assert seat_out_of_lane(title) == "", title


def test_her_applications_mostly_reach_her():
    """Every title rule is checked against her real applications (ledger, 15 Dec 2026): 39 of 43
    reach her; the 4 parked are seats on her own out-list (2 product manager, 1 software engineer,
    1 forward deployed engineer). A wider veto that parks her interview title fails here."""
    from src.core.fit_gate import seat_out_of_lane
    applied = ["AI Automation Engineer", "AI Automation Engineer", "AI Process Engineer",
               "Junior Applied AI Engineer (LLM Systems)", "Senior AI Engineer at GENTY recruitment",
               "AI Engineer", "Forward Deployed AI Engineer", "Applied AI Engineer – Agentic Systems",
               "GTM Engineer / AI Engineer", "Growth Automation Engineer",
               "AI Agentic Engineer Focused on SDLC for AI-Driven Agent Systems"]
    assert [t for t in applied if seat_out_of_lane(t)] == []


@pytest.mark.parametrize("title", TITLES)
def test_career_gate_passes_lane_title(title):
    job = {"title": title, "company": "Quetzal Studio",
           "location": LOCATION, "description": NEUTRAL_DESC}
    assert JobGate.passes(job), f"career gate drops lane title: {title}"


@pytest.mark.parametrize("title", TITLES)
def test_iron_clad_passes_lane_title(title):
    assert iron_clad_fit(title, LOCATION, NEUTRAL_DESC), f"iron_clad_fit drops: {title}"


@pytest.mark.parametrize("title", TITLES)
def test_title_on_lane(title):
    assert title_on_lane(title), f"title_on_lane drops: {title}"


@pytest.mark.parametrize("title", TITLES)
def test_judge_prompt_names_lane_title(title):
    assert title in llm_judge._PROMPT


def test_judge_prompt_formats_and_carries_guards():
    rendered = llm_judge._PROMPT.format(feedback="", title="x", company="y",
                                        location="z", desc="d")
    for guard in ("UTC-5", "EMPLOYEES only", "NEVER use reputation", "NO GUESSES",
                  "SEATS SHE RULED OUT", "$3,000", "YEARS OF EXPERIENCE",
                  "whatever N is"):
        assert guard in rendered, guard
    assert "__LANES__" not in rendered
    assert "hands-on\n   BUILDER" not in rendered
    # 2026-10-06: no lane may read as secondary (the Shortical "not her primary lanes" veto).
    assert "ALL of these lanes are EQUAL targets" in rendered
    assert "are her CORE lanes, not exceptions" not in rendered
    # 2026-10-06 (review): the executive-support lane Elena kept was still vetoed under
    # criterion 4 as "primarily administrative". Both halves of the fix must stay in the prompt.
    assert ("AI-qualified executive support is NOT generic administration: an\n"
            "   executive assistant or chief of staff whose listing asks for AI tools or automation "
            "(ChatGPT,\n   Claude, Zapier, Make, n8n, agents) is lane g, even when the role also "
            "covers inbox, calendar\n   and board materials. Never reject it as \"administrative\"."
            ) in llm_judge._PROMPT
    assert ("An executive or personal assistant whose listing asks the assistant to use or build "
            "AI tools or automations IS this lane, even when the role also covers inbox, calendar "
            "and travel.") in rendered


def test_criterion_4_lane_letter_points_at_executive_support():
    # Criterion 4 names the executive-support lane by LETTER ("is lane g"). A lane inserted
    # before it would silently point the judge at another lane; this fails first instead.
    assert "is lane g," in llm_judge._PROMPT
    assert "g) AI-QUALIFIED EXECUTIVE SUPPORT" in target_lanes.render_lane_names_for_prompt()
    assert "   g) AI-QUALIFIED EXECUTIVE SUPPORT — " in llm_judge._PROMPT


def test_scoring_prompt_uses_shared_lanes():
    from src.agents.job_matcher import JobMatcher
    src = inspect.getsource(JobMatcher._ai_deep_analysis)
    assert "render_lanes_for_prompt" in src
    assert "Staff/Principal/Lead engineer role" not in src
    # 2026-10-06: the +20 lane bullet hand-wrote the names and kept the dropped evaluation lane
    # while omitting creative AI. It now renders them from target_lanes, like the judge.
    assert "render_lane_names_for_prompt" in src
    assert "{lane_names}" in src
    assert "expert AI evaluation" not in src


@pytest.mark.parametrize("title", ["Senior Software Engineer (Java)", "VP Sales",
                                   "Executive Assistant", "Account Manager"])
def test_gate_still_rejects_off_lane(title):
    job = {"title": title, "company": "Quetzal Studio", "location": LOCATION,
           "description": "Fully remote role, open to Latin America."}
    assert not JobGate.passes(job), title


# NEUTRAL_DESC names Claude/Cursor/GPT, so it proves nothing about the AI-work check for a
# lane whose postings name video models instead. A real creative posting, shaped like the
# one that failed the live probe on 2026-09-28 ("AI Video Producer" parked by iron_clad_fit).
CREATIVE_DESC = (
    "Produce short-form films end to end with generative video models. Own concept, shot "
    "generation, edit, sound and publishing. Experience orchestrating multiple AI video "
    "tools required. Fully remote, open to candidates anywhere in Latin America."
)


CREATIVE_TITLES = [t for lane in target_lanes.LANES
                   if lane["name"] == "CREATIVE AI & GENERATIVE MEDIA SYSTEMS"
                   for t in lane["titles"]]


def test_creative_lane_exists():
    assert len(CREATIVE_TITLES) >= 10


@pytest.mark.parametrize("title", CREATIVE_TITLES)
def test_iron_clad_passes_creative_title_on_a_real_creative_posting(title):
    assert iron_clad_fit(title, LOCATION, CREATIVE_DESC), f"iron_clad_fit drops: {title}"


@pytest.mark.parametrize("title", ["Video Editor", "Video Producer", "Motion Graphics Artist",
                                   "Social Media Content Creator"])
def test_plain_media_roles_stay_off_lane(title):
    # The creative lane is generative-AI production, not every media job.
    assert not title_on_lane(title), title


# 2026-10-06 Professional Outlook p.7 ("Where I fit") — the 17 titles she publishes, copied as
# written and grouped as she groups them. Kept HERE, not imported from target_lanes, so deleting a
# title from the registry fails this test instead of silently agreeing with itself. Every title in
# the registry already runs through the career gate, iron_clad_fit and title_on_lane above.
OUTLOOK_TITLES = {
    "AI operations & implementation": (
        "AI Operations Lead", "AI Implementation Lead", "AI Automation Lead",
        "AI Workflow Architect", "AI Systems Operator", "Agentic Workflow Designer"),
    "AI product & transformation": (
        "AI Product & Automation Lead", "AI Transformation Lead", "AI Innovation Lead",
        "AI Adoption Lead", "Generative AI Product Lead", "AI Prototyping Lead"),
    "Creative technology": (
        "Creative Technologist — GenAI", "Generative AI Producer", "Creative AI Pipeline Builder",
        "GenAI Production Lead", "AI Innovation Producer"),
}
ALL_OUTLOOK_TITLES = [t for ts in OUTLOOK_TITLES.values() for t in ts]


def test_outlook_list_is_complete():
    assert len(ALL_OUTLOOK_TITLES) == 17


@pytest.mark.parametrize("title", ALL_OUTLOOK_TITLES)
def test_every_outlook_title_is_a_lane_title(title):
    assert title in TITLES, f"Professional Outlook title missing from target_lanes: {title}"


@pytest.mark.parametrize("title", OUTLOOK_TITLES["Creative technology"])
def test_outlook_creative_titles_sit_in_the_creative_lane(title):
    assert title in CREATIVE_TITLES, title


def test_domain_expert_evaluation_lane_is_reopened():
    # corrects: "Elena dropped the expert-AI-evaluation lane (6 Oct 2026)" — was dropped, now re-opened
    # for DOMAIN-EXPERT gigs only, because of her 15 Dec 2026 decision (quoted above). The old 6 Oct
    # lane's generic titles stay out: the new lane names her domains (law, business, Russian-English).
    lane = next(l for l in target_lanes.LANES if "EVALUATION" in l["name"])
    assert lane["name"] == "AI TRAINING & EVALUATION — DOMAIN EXPERT (contract)"
    for domain in ("law", "executive", "Russian-English"):
        assert domain in lane["work"], domain
    for no in ("coding", "GitHub", "HubSpot"):
        assert no in lane["not"], no
    for gone in ("LLM Evaluator", "AI Red Team Specialist", "AI Tutor, Business & Product"):
        assert gone not in TITLES, gone
    # Criterion 4 keeps coding / GitHub / HubSpot-admin gigs out and points domain-expert gigs at lane f.
    assert ("coder, a software engineer, a GitHub / HubSpot / CRM admin or any other hands-on tool\n"
            "   specialist, or a domain that is not hers.") in llm_judge._PROMPT
    assert "IS lane f: never\n   reject it as \"non-AI\"" in llm_judge._PROMPT
    assert "Training, grading or evaluating an AI model IS AI work." in llm_judge._PROMPT
    assert "   f) AI TRAINING & EVALUATION — DOMAIN EXPERT (contract) — " in llm_judge._PROMPT
    assert "(Elena dropped that lane)" not in llm_judge._PROMPT


def test_ai_leadership_is_no_longer_a_lane():
    # 2026-12-15: head of AI / CAIO / CTO / VP are Tier 3 (Elena's lane decision).
    assert "AI LEADERSHIP IS A LANE" not in llm_judge._PROMPT


def test_creative_lane_letter_after_the_drop():
    # The judge cites lanes by letter ("3h - ..."); dropping the evaluation lane moved creative
    # from i to h. Nothing parses the letter — this pins what the log lines will now say.
    assert "   h) CREATIVE AI & GENERATIVE MEDIA SYSTEMS — " in llm_judge._PROMPT
    assert "i) " not in target_lanes.render_lane_names_for_prompt()


def test_outlook_fit_lines_are_her_words():
    assert target_lanes.OUTLOOK_NOT_MY_FIT == (
        "Roles whose core value is unaided coding, algorithm drills or live coding — "
        "or proving the work can be done without AI.")
    for step in ("business problem", "system design", "deployment", "metrics", "iteration"):
        assert step in target_lanes.OUTLOOK_GOOD_FIT


def test_iron_clad_still_rejects_us_only():
    # 2026-10-29: NEUTRAL_DESC carries "open to candidates anywhere in Latin America",
    # a residency sentence that now (rightly) outranks a country tag — see the Scale
    # Army tests below. A US tag with no such sentence in the body is still parked.
    desc = NEUTRAL_DESC.replace("open to candidates anywhere in Latin America", "")
    assert "open to candidates" not in desc
    assert not iron_clad_fit("AI Implementation Lead", "Remote — United States", desc)


def test_iron_clad_us_tag_with_latam_residency_sentence_passes():
    # The body says in so many words that LATAM residents may apply; the tag is a label.
    assert iron_clad_fit("AI Implementation Lead", "Remote — United States", NEUTRAL_DESC)


def test_research_scientist_not_on_lane():
    assert not title_on_lane("Machine Learning Research Scientist")


@pytest.mark.parametrize("rel", ["src/autonomous/job_monitor.py",
                                 "src/scrapers/getonbrd_jobs.py",
                                 "src/search/serpapi_jobs_ingest.py"])
def test_sources_search_for_new_lanes(rel):
    # 2026-12-15: was "chief ai officer" / "ai product manager" (lanes opened 16 Sep, ruled out 15 Dec).
    text = (ROOT / rel).read_text(encoding="utf-8").lower()
    assert "ai transformation" in text
    assert "chief of staff" in text


# 2026-12-15 (lanes v2): the searches and the judge must agree. Lanes v1 took "AI automation engineer" out of every
# search the same morning lanes v2 made it her lane c title, so the judge approved a title nobody searched for.
@pytest.mark.parametrize("rel", ["src/autonomous/job_monitor.py",
                                 "src/search/serpapi_jobs_ingest.py"])
def test_her_interview_title_is_searched(rel):
    text = (ROOT / rel).read_text(encoding="utf-8").lower()
    assert "'ai automation engineer" in text or '"ai automation engineer"' in text


def test_paid_searches_never_buy_parked_seats():
    from src.core.fit_gate import seat_out_of_lane
    from src.search import serpapi_jobs_ingest as ingest
    for q in ingest.JOBS_QUERIES:
        title = re.split(r"\s+remote\b", q, flags=re.I)[0]
        # A parked seat that feeds the client-lead door (a company hiring a fractional CTO may need her as a
        # consultant) is searched on purpose; any other parked seat would be a paid search for nothing.
        assert not seat_out_of_lane(title) or ingest._client_intent(title), \
            f"paid query {q!r} searches for a seat fit_gate parks and no door uses"


def test_her_interview_title_passes_every_gate():
    from src.core.fit_gate import seat_out_of_lane
    assert "AI Automation Engineer" in TITLES
    assert not seat_out_of_lane("AI Automation Engineer")
    assert title_on_lane("AI Automation Engineer")


def _load_feedback_sync():
    path = ROOT / "scripts" / "judge_feedback_sync.py"
    spec = importlib.util.spec_from_file_location("judge_feedback_sync_t", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_feedback_strips_cover_letter_template():
    mod = _load_feedback_sync()
    # Verbatim shape of the bot note that polluted 10 of 12 negatives in production.
    bot_only = ("COVER LETTER — drafted against this posting (openai). Read it, then paste. "
                "--- I am applying for the AI Solutions Architect position at HireHawk. "
                "I have extensive experience shipping live AI systems.")
    assert mod._rejection_reason([{"body": bot_only}], "AI Solutions Architect") == ""
    hers = "Not a fit: they want a Java engineer who writes code by hand all day."
    assert mod._rejection_reason([{"body": hers}], "AI Engineer").startswith("her reason")


# 2026-10-29 — Scale Army: the body says "open to candidates based in LATAM, Africa,
# and Eastern Europe" while Ashby's location field carries the recruiter's own
# address, "Egypt" (a COUNTRY_LOCK word). Measured on their 77 open roles: 2 passed,
# 75 parked — the SEO & GEO Operator among them. The specific residency sentence
# must outrank the general tag, exactly as the exclusion rule already does.
SCALE_ARMY_DESC = (
    "This role is open to candidates based in LATAM, Africa, and Eastern Europe. "
    "Please note that as this role supports U.S.-based clients, candidates must be "
    "available to work during U.S. business hours. Fully Remote | 9AM - 5PM PST. "
    "Comfortable using AI tools such as Claude Code as part of production workflows."
)


def test_residency_sentence_including_latam_outranks_recruiter_country_tag():
    assert iron_clad_fit("AI Native Senior SEO & GEO Operator",
                         "Egypt / Argentina / Ethiopia", SCALE_ARMY_DESC)


def test_residency_roster_without_panama_still_parks():
    # A roster in the body that names countries and not Panama keeps winning.
    desc = ("Location: Remote — Uruguay, Colombia, Peru, or Paraguay preferred. "
            "You will work with Claude and Cursor on automation for founders.")
    assert not iron_clad_fit("AI Workflow Specialist", "Remote — Worldwide / LATAM", desc)


def test_latam_as_a_market_is_not_a_residency_statement():
    # 2026-07-31 StatusNeo class: a region named as a MARKET must not open the gate.
    desc = ("We are a global company with retail partners across LATAM and the US. "
            "You will work with Claude and Cursor on automation for founders.")
    assert not iron_clad_fit("AI Workflow Specialist", "Remote — India", desc)


def test_security_seats_are_parked_her_lanes_are_not():
    """15 Dec 2026, Elena: "I'm not a security specialist" — after 'Fractional CISO @ Empirical' reached
    I Act TODAY. Security seats park by title; her implementation / strategy / operations titles stay open."""
    from src.core.fit_gate import seat_out_of_lane
    for t in ["Empirical - Fractional CISO", "Chief Information Security Officer", "Cybersecurity Analyst",
              "Security Engineer (AI)", "Head of Security"]:
        assert seat_out_of_lane(t), t
    for t in ["AI Implementation Lead", "Enterprise Implementation Manager (Remote LATAM or US)",
              "AI Strategist (Fractional or Full-time)", "AI Automation Engineer", "Trust & Safety Specialist",
              "Social Security Benefits Specialist"]:
        assert not seat_out_of_lane(t), t
