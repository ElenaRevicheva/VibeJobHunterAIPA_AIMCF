"""
Elena's target lanes — the ONE list every screening layer is checked against.

Why this file exists (2026-09-16). The lanes were written out separately in seven
places: two search lists, the career gate, the fit gate, the keyword scorer, the
AI scoring prompt and the LLM judge. Every lane change edited the files in view
and missed others. "AI Product Manager" was opened on 2026-08-05 in the gates and
the searches but never reached the judge — so those jobs passed every gate, scored
85-100, and were vetoed at the last step for four straight days of zero leads.

Now:
  * the LLM judge and the AI scoring prompt RENDER their lane text from here, so
    those two can never disagree with each other again;
  * evals/test_target_lanes.py fails if the career gate, the fit gate, or the
    unverified-posting title check rejects ANY title listed below.

Adding a lane = add it here, run `pytest evals/test_target_lanes.py`, and fix
whichever layer the test names. A lane is only open when that test is green.

Stdlib only: this is imported by the judge, which the SerpAPI ingest process also
loads, and that process runs under system python3.
"""

HOME_TEXT = "Panama (Latin America), UTC-5 all year"
MIN_PAY_TEXT = "$3,000 USD per month"

# 2026-10-06 Professional Outlook p.7 ("Where I fit") and p.8 — her own published words, copied
# as written (p.8's sentence minus its "I'm looking for" opener). The judge renders them, so what
# VJH counts as "her job" is what she tells employers it is. Braces forbidden, same as the lanes:
# the judge prompt goes through str.format().
OUTLOOK_LOOKING_FOR = ("a team that wants someone to own the path from an ambiguous problem to a "
                       "deployed, measurable AI system")
OUTLOOK_GOOD_FIT = ("business problem → process → system design → AI & tools → implementation → "
                    "deployment → people → metrics → iteration")
OUTLOOK_NOT_MY_FIT = ("Roles whose core value is unaided coding, algorithm drills or live coding — "
                      "or proving the work can be done without AI.")

# Each title is a REAL posting shape. Titles are what the tests push through the
# gates, so keep them as employers actually write them.
# 2026-12-15 (Elena's lane decision, her words: "i approve tier 1 and tier 2. plus AI trainer or
# evaluator gigs - for ex, like micro1 - but only when it does not require to be a manual coder or
# github or hubspot or any other manual specialist because my agents implement the work").
# Tier 1 = lanes a-d and g; Tier 2 = e (GEO/AEO) and h (creative), full-time AI strategist sits in b;
# f is the re-opened domain-expert trainer / evaluator lane. Tier 3 is OUT and has no lane:
# engineer / developer seats, solutions architect / solutions engineer / forward deployed engineer,
# head of AI / chief AI officer / CTO / VP, product manager seats. Four lanes that carried those
# seats were replaced: "AI PRODUCT & PROGRAM MANAGEMENT", "AI SOLUTIONS ARCHITECTURE & CONSULTING",
# "AI LEADERSHIP & TRANSFORMATION" and "AI-AUGMENTED BUILDER / INTEGRATION" (their history is in git,
# 882f02d and before). Her ledger (577 decisions, read on Oracle 15 Dec): she applied to 6% of the
# engineer seats she was shown, 4% of solutions-architect seats, 0% of head-of-AI / CAIO / CTO, and
# 26-40% of the implementation, automation-specialist, operations and strategist seats kept here.
# Letters g and h did not move: criterion 4 names "lane g" and old log lines cite "3h".
# fit_gate.seat_out_of_lane() vetoes the Tier 3 and hands-on-specialist TITLES upstream, so no
# title below may be a stack-named engineer / developer, architect-of-solutions, product manager,
# head of AI, CTO or VP (evals/test_target_lanes.py pushes every title through that veto).
# corrects (same day): "no title may contain engineer" — "AI Automation Engineer" and "AI Process
# Engineer" are lane c titles, because her only two interviews came from the first.
LANES = (
    {
        "name": "AI IMPLEMENTATION, ADOPTION & ENABLEMENT",
        "work": ("leading how a company puts AI to work — choosing where it pays, rolling AI tools, "
                 "agents and automations out into real teams and processes, training the people "
                 "who use them, and measuring the result. She owns the outcome and directs the "
                 "build; her AI agents do the hands-on implementation."),
        "titles": (
            "AI Implementation Lead",
            "AI Implementation Manager",
            "AI Implementation Specialist",
            "AI Adoption Lead",
            "AI Adoption Manager",
            "AI Enablement Lead",
            "AI Enablement Manager",
            "AI Enablement Specialist",
            "AI Deployment Lead",
            "AI Deployment Specialist",           # she applied (EMEA & LATAM posting)
            "AI Transformation Lead",
            "AI Transformation Manager",
            "AI Innovation Lead",
            # Professional Outlook p.7 ("AI product & transformation"): product LEAD titles she
            # publishes as hers stay; product MANAGER / OWNER seats are Tier 3.
            "AI Product & Automation Lead",
            "Generative AI Product Lead",
            "AI Prototyping Lead",
        ),
    },
    {
        "name": "AI STRATEGY & CONSULTING",
        "work": ("advising founders and leadership teams what to do with AI and where it pays, "
                 "turning that into a plan, and leading the plan into delivery — as a fractional "
                 "consultant or a full-time AI strategist. Seven years as Deputy CEO and Chief "
                 "Legal Officer is exactly the fit; seniority is never a reason to reject here."),
        "titles": (
            "AI Strategist",
            "AI Strategy Lead",
            "AI Strategy Consultant",
            "AI Consultant",
            "AI Solutions Consultant",
            "AI Systems Consultant",
            "AI Automation Consultant",
            "Applied AI Consultant",              # she applied (Applied AI Senior Consultant)
            "Fractional AI Consultant",
            "Fractional AI Advisor",
            "AI Advisor",
            "AI Deployment Strategist",           # she applied
            "Forward Deployed AI Strategist",
            "Forward Deployed Strategist",        # she applied; a strategist, not an engineer seat
            "AI Governance Lead",
            "Technical Solutions Manager",        # she applied
            "Technical Account Manager",          # Sr. Technical Account Manager, she applied
            "Technical Account Manager, AI Automation Platform",
        ),
    },
    {
        "name": "AI AUTOMATION & WORKFLOW",
        "work": ("designing and owning AI workflows, automations and agents end to end — n8n, Make, "
                 "Zapier, Clay and LLMs — and running them in production. Designing and owning the "
                 "workflow is the job; she directs AI agents to build it."),
        "not": ("hands-on specialist seats whose job IS one tool — an expert n8n / Make / Zapier "
                "builder for hire, a HubSpot, Salesforce or GitHub specialist or admin — and any seat "
                "whose core requirement is hand-written code (years of software engineering, strong "
                "Python or TypeScript). A role that uses such tools to deliver an outcome is in this "
                "lane, whatever its title: an AI Automation Engineer building with AI tools and "
                "no-code is in it."),
        "titles": (
            "AI Automation Specialist",           # she applied 3 times
            "AI Automation Engineer",             # her ONLY two interviews came from this title
            "AI Process Engineer",                # she applied; judged on the posting, not the word
            "AI Automation Manager",
            "AI Automation Lead",
            "AI Automation Architect",
            "AI Workflow Automation Manager",     # she applied
            "AI Workflow Automation Specialist",
            "Workflow Automation Specialist",
            "AI Workflow Architect",
            "Agentic Workflow Designer",
            "AI & Business Automation Specialist",  # she applied
            "Conversational AI Designer",
            "Chatbot Designer",
            "AI Process Improvement Lead",
            "AI Solutions Specialist",
        ),
    },
    {
        "name": "AI OPERATIONS",
        "work": ("running AI operations at a small AI-first company — owning the AI systems in "
                 "production, the processes around them and the people who use them, and reporting "
                 "what they deliver."),
        "titles": (
            "AI Operations Lead",
            "AI Operations Manager",
            "AI Operations Specialist",
            "AI Operations & Growth Lead",        # she applied
            "AI Agent Operations Manager",
            "AgentOps Lead",
            "AI Systems Operator",
            "Business Operations Lead, AI",       # she applied to an AI operations & growth lead
            "Head of AI Operations",
            "Head of AI Automation",
        ),
    },
    {
        "name": "GEO / AEO / AI SEARCH VISIBILITY",
        "work": ("making companies visible and quotable in AI answers and search — generative- "
                 "and answer-engine optimization, AI-crawler access, structured data, "
                 "technical SEO. She built and runs a full production stack for this."),
        "titles": (
            "GEO Specialist",
            "GEO Manager",
            "AEO Lead",
            "AEO Specialist",
            "AI Search Visibility Lead",
            "LLM Visibility Manager",
            "AI Discovery Manager",
            "Technical SEO Lead",
            "Technical SEO Manager",
            "AI SEO Strategist",
            "Generative Engine Optimization Specialist",
            "Answer Engine Optimization Manager",
        ),
    },
    {
        # 2026-12-15: RE-OPENED (Elena, her words above). corrects: "Elena dropped the expert-AI-
        # evaluation lane (6 Oct 2026)" — was dropped, now re-opened for DOMAIN-EXPERT gigs only,
        # because of her 15 Dec decision. Her micro1 record matches: she turned down "GitHub
        # Specialist", "HubSpot Specialist" and "AI Software Engineering Domain Expert", and is in
        # the pipeline for "Russian Bilingual Expert".
        "name": "AI TRAINING & EVALUATION — DOMAIN EXPERT (contract)",
        "work": ("teaching and grading AI models as a DOMAIN expert, usually as an hourly contract: "
                 "law and legal reasoning (she was Deputy CEO and Chief Legal Officer), executive "
                 "and business judgement, and Russian-English language work. The work is expert "
                 "judgement written in plain language, and teaching or grading an AI model IS AI "
                 "work; no coding is needed or wanted."),
        "not": ("coding, software-engineering, GitHub, HubSpot-admin or other hands-on specialist "
                "gigs; gigs in a domain that is not hers (mathematics, medicine, science); plain data "
                "labelling or image / video annotation. Her agents implement; she is the domain "
                "expert."),
        "titles": (
            "AI Trainer, Legal Domain Expert",
            "Legal AI Evaluator",
            "AI Tutor, Law",
            "AI Trainer, Business & Executive Strategy",
            "AI Evaluator, Business Domain Expert",
            "Russian Language AI Trainer",
            "Russian-English AI Evaluator",
        ),
    },
    {
        "name": "AI-QUALIFIED EXECUTIVE SUPPORT",
        # 2026-10-06: the last sentence is new. Elena kept this lane on 6 Oct, yet the judge
        # still vetoed it as "4. This role is primarily administrative" — even for
        # "AI-Forward Executive Assistant to the CEO", a title listed below, when the listing
        # asked for Zapier/Make automations next to inbox and calendar work. A role that covers
        # inbox and calendar AND asks for AI tooling is this lane, not the "not" line.
        "work": ("running and automating a founder's or executive's operations with AI tools "
                 "(ChatGPT / Claude, Zapier / Make / n8n, agents, research and reporting "
                 "automation). An executive or personal assistant whose listing asks the "
                 "assistant to use or build AI tools or automations IS this lane, even when the "
                 "role also covers inbox, calendar and travel."),
        "not": ("generic administrative, secretarial, calendar-only, household, lifestyle or "
                "travel-concierge assistants with no AI or automation in the work itself."),
        "titles": (
            "AI Chief of Staff",
            "Chief of Staff, AI",
            "Chief of Staff to the CEO, AI",      # 2026-12-15: she applied (LatAm, Tech/Telecom)
            "AI Executive Assistant",
            "AI-Proficient Executive Assistant",
            "AI-Forward Executive Assistant to the CEO",
            "AI Personal Assistant",
            "AI Operations Assistant to the Founder",
            "Executive Operations Manager, AI",
        ),
    },
    {
        # 2026-09-28 (Elena: "Make step 2"). Her creative work was invisible to her own job search:
        # not one creative word in any lane, so VJH never searched for it and the judge would have
        # rejected it as marketing. Evidence she can show: 8 published AI films from an automated
        # production pipeline (atuona.xyz/aifilmstudio), 99 published poems in two languages, a bot
        # that drives a dozen image and video models with an LLM as director. In this field,
        # operating the models IS the production method — nothing to apologise for.
        # Added LAST so the letters the judge cites for the other lanes do not shift.
        # 2026-10-06: dropping the evaluation lane moved this one from 3i to 3h. Nothing in the
        # code parses lane letters (grepped); only old log lines say "3i".
        # 2026-12-15: still 3h (Tier 2). "Creative AI Engineer" left: an engineer seat is Tier 3.
        "name": "CREATIVE AI & GENERATIVE MEDIA SYSTEMS",
        "work": ("designing and running generative image, video and audio production end to end — "
                 "concept and narrative, directing the models, and building the pipeline that takes "
                 "an idea to a finished, published film or campaign. Hands-on generation with AI "
                 "models is the craft here."),
        "not": ("video editing, motion graphics, graphic design, photography or social-media content "
                "work done without generative AI; paid-media buying; influencer or UGC gigs."),
        "titles": (
            "Creative Technologist, Generative AI",
            "Creative Technologist (AI)",
            "Generative AI Producer",
            "AI Video Producer",
            "AI Filmmaker",
            "Generative AI Creative Lead",
            "AI Creative Technology Lead",
            "GenAI Production Lead",
            "AI Content Production Lead",
            "AI Innovation Producer",
            "Head of Generative AI Content",
            # 2026-10-06 Professional Outlook p.7 ("Creative technology"), written as she
            # publishes them. The comma form above stays: employers write both.
            "Creative Technologist — GenAI",
            "Creative AI Pipeline Builder",
            "GenAI Creator for Agentic Creative Workflows",  # 2026-12-15: she applied
        ),
    },
)


def all_titles():
    """Every target title, in lane order."""
    for lane in LANES:
        yield from lane["titles"]


def _letter(i: int) -> str:
    return chr(ord("a") + i)


def _no_braces(text: str) -> str:
    if "{" in text or "}" in text:
        raise ValueError("target lane text must not contain braces")
    return text


def render_lanes_for_prompt(indent: str = "   ") -> str:
    """The lane block both LLM prompts embed. Braces are forbidden: the judge's
    prompt is later passed through str.format()."""
    out = []
    for i, lane in enumerate(LANES):
        out.append(f"{indent}{_letter(i)}) {lane['name']} — {lane['work']}")
        out.append(f"{indent}   Titles include: " + "; ".join(lane["titles"]) + ".")
        if lane.get("not"):
            out.append(f"{indent}   DISQUALIFY the non-AI version: {lane['not']}")
    return _no_braces("\n".join(out))


def render_lane_names_for_prompt() -> str:
    """'a) NAME, b) NAME, ...' — the same letters render_lanes_for_prompt prints.
    2026-10-06: the judge named only some lanes as her "CORE" ones and vetoed the rest as
    "not aligned with her primary target lanes" (Shortical, 5 Oct). Rendering EVERY name from
    here means a lane added later is equal in the prompt the day it is added."""
    return _no_braces(", ".join(f"{_letter(i)}) {lane['name']}" for i, lane in enumerate(LANES)))



# 2026-12-15 — ONE text for "what is a hands-on coding seat", read by the judge (criterion 3 (iv)) and by the
# LangGraph scorer's deep analysis (src/agents/job_matcher.py). Before this, the scorer had only a bare "-25 for
# coding" and scored both of her interview postings 35/100 (discarded below the route line of 55) while the
# judge approved them 3/3 — two parts of one pipeline disagreeing about the same posting. Elena: "all the
# workflow of VJH should with all its tools should serve right lanes without contradiction to each other".
_CODING_RULE_LINES = (
    '"Python is a plus", "familiar with APIs" or "comfortable reading code" is NOT (iv).\n',
    'Nor is versioning work in GitHub, writing lightweight scripts with AI coding tools\n',
    '(Claude Code, Codex, Cursor), connecting APIs, webhooks and JSON, or using HubSpot or\n',
    'GoHighLevel inside a workflow: she does all of that through her agents, and both of her\n',
    'interviews asked for it. Her "no GitHub / HubSpot" rule means a seat whose job IS\n',
    'that one tool (a GitHub or HubSpot specialist or admin), never a role that uses it.\n',
    'WORKED EXAMPLES from her own record (15 Dec 2026):\n',
    '- IN lane c, NOT (iv) — her interview: "AI Automation Engineer". Must-have: hands-on\n',
    '  Make.com / Zapier / n8n workflows; Claude or ChatGPT API, prompt engineering,\n',
    '  structured outputs; integrating GoHighLevel, ClickUp, HubSpot, Slack; APIs, webhooks,\n',
    '  data mapping; read and write JSON. Nice-to-have: basic JavaScript or Python.\n',
    '- IN lane c, NOT (iv) — her other interview: "AI Automation Engineer". Ships AI agents\n',
    '  and automations; n8n / Make / Zapier; strong GitHub discipline and shareable GitHub\n',
    '  work; comfort with Claude Code, Codex or Cursor; connect APIs, write lightweight\n',
    '  scripts, debug broken workflows; business judgement about the outcome first.\n',
    '- (iv), reject: "Applied AI Engineer — strong TypeScript and Python required";\n',
    '  "AI Workflow Automation Manager — strong hands-on Python required for automation".',
)


def render_coding_rule_for_prompt(indent: str = "     ") -> str:
    """What is NOT a coding seat, with her own interview postings as worked examples (no employer named)."""
    return _no_braces("".join(indent + line if line.strip() else line for line in _CODING_RULE_LINES))

def render_fit_for_prompt(indent: str = "  ") -> str:
    """2026-10-06: her Professional Outlook's GOOD FIT / NOT MY FIT lines, for the LLM prompts.
    "Unaided" is the word that matters, so the text says so: coding THROUGH her AI environment
    is her work, and the line must never become a wider coding veto than the judge's own.
    2026-12-15: corrects "coding THROUGH her AI environment is her work" — was read by the judge
    as "a hands-on coding job is her work", now says her agents write the code and a job whose
    core requirement is hand-written code is not her fit (Elena: "my agents implement the work")."""
    return _no_braces("\n".join((
        f"{indent}GOOD FIT — {OUTLOOK_LOOKING_FOR}: {OUTLOOK_GOOD_FIT}.",
        f"{indent}NOT MY FIT — {OUTLOOK_NOT_MY_FIT}",
        f"{indent}Her AI agents write the code; she directs, reviews and owns it. A job whose core "
        f"requirement is hand-written code (years of software engineering, strong Python or "
        f"TypeScript) is NOT her fit; building with AI tools, agents and no-code IS.",
    )))
