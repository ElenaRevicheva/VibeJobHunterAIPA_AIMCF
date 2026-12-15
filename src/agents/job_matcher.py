"""
AI-powered job matching and scoring - PRODUCTION v3.0

CHANGES (2024-12-18):
✅ Added bias compensation (post-processing scores)
✅ Evidence-based threshold tuning (60 auto-apply, 58 outreach, 55 review)
✅ Enhanced logging for transparency
✅ Multi-channel routing support

Dimensional Scoring (from roadmap):
- AI product ownership: 25 points
- 0→1 autonomy: 25 points  
- Full-stack / infra: 20 points
- Business exposure: 15 points
- Bilingual / global: 5 points
- Web3 (optional): 10 points

Total: 100 points base → bias compensation → final routing
"""
import logging
import json
import os
import re
from typing import List, Tuple, Dict, Optional
from anthropic import Anthropic
from ..utils.claude_helper import call_claude_sync

from ..core.models import Profile, JobPosting
from ..core.config import get_settings
from .founding_engineer_scorer import FoundingEngineerScorer

logger = logging.getLogger(__name__)

# Feature flag for deep AI analysis (costs API tokens)
USE_AI_DEEP_ANALYSIS = os.getenv("USE_AI_JOB_ANALYSIS", "true").lower() == "true"

# ─────────────────────────────────────────────────────────────────────────────
# AI-TRUST GUARDS (added 2026-07-29 — the Appspring incident)
#
# Real Oracle log evidence, "Appspring — Senior Python Developer" (torre.ai),
# surfaced to Elena THREE times with a fresh HubSpot deal each time:
#
#  Jul 28: Claude ran and scored it 45/100. Its stated reason was correct —
#          "description is incomplete with no specific requirements listed,
#          making it impossible to assess true role seniority or scope".
#          Then max(ai_score, 50) rewrote 45 → 50, the 65/35 blend gave 58,
#          bias compensation added +9 → 67 → human_review. Elena was pinged.
#  Jun 23 + Jul 8: Claude 400 (credit exhausted) → Groq 429 (TPD limit,
#          99.4K/100K used) → NO AI signal at all. Keyword bonuses alone
#          produced 81 → the *submit* band. A total AI outage behaved exactly
#          like "no objection".
#
# Guards below: (1) no floor under the AI score — a low score is a signal, not
# noise; (2) a low AI score VETOES the actionable bands; (3) an AI outage BLOCKS
# instead of failing open — "no opinion" is not "good fit".
#
# Caps are set below every actionable threshold in the fleet:
#   langgraph nodes.py  OUTREACH_THRESHOLD = 55
#   orchestrator.py     OUTREACH_THRESHOLD = 58
# ─────────────────────────────────────────────────────────────────────────────
AI_SCORE_FLOOR      = float(os.getenv("VJH_AI_SCORE_FLOOR", "0"))       # was hard-coded 50
AI_LOW_FIT_VETO     = float(os.getenv("VJH_AI_LOW_FIT_VETO", "50"))     # AI score below this = poor fit
AI_VETO_SCORE_CAP   = float(os.getenv("VJH_AI_VETO_SCORE_CAP", "54"))   # < 55 → discard band
AI_OUTAGE_SCORE_CAP = float(os.getenv("VJH_AI_OUTAGE_SCORE_CAP", "54"))
# Rate limit for the "AI is down, VJH is holding leads back" Telegram alert.
# Without this the fix trades noisy false positives for a SILENT zero-lead day.
AI_OUTAGE_ALERT_EVERY_HOURS = float(os.getenv("VJH_AI_OUTAGE_ALERT_HOURS", "6"))
_AI_OUTAGE_ALERT_STATE = "autonomous_data/ai_outage_alert.json"


# ─────────────────────────────────────────────────────────────────────────────
# Word-boundary keyword matching.
#
# Bias compensation used plain `kw in description` substring tests. That is how
# bare "agents" awarded +5_ai_productivity — it hits "insurance agents",
# "support agents", "field agents", and any employer blurb that merely mentions
# agents. Two-letter tokens like "dx" are the same landmine class.
# ─────────────────────────────────────────────────────────────────────────────
_KW_RE_CACHE: Dict[str, "re.Pattern"] = {}


def _kw_hit(keyword: str, text: str) -> bool:
    """True if `keyword` appears in `text` as a whole word (plural-tolerant)."""
    pat = _KW_RE_CACHE.get(keyword)
    if pat is None:
        pat = re.compile(r"\b" + re.escape(keyword) + r"(?:s|es)?\b", re.I)
        _KW_RE_CACHE[keyword] = pat
    return bool(pat.search(text or ""))


def _alert_ai_outage(company: str, title: str) -> None:
    """
    Tell Elena on Telegram that VJH is holding leads back because the deep-analysis
    LLMs are down. Rate-limited, best-effort, never raises: a scoring path must not
    die because Telegram is unreachable.

    Sync urllib on purpose — calculate_match_score runs inside LangGraph's sync
    node executor, where there is no event loop to await TelegramNotifier on.
    """
    try:
        from datetime import datetime, timezone, timedelta
        from pathlib import Path
        import urllib.request
        import urllib.parse

        token = os.getenv("TELEGRAM_BOT_TOKEN")
        chat_id = os.getenv("TELEGRAM_CHAT_ID")
        if not token or not chat_id:
            return

        state_path = Path(_AI_OUTAGE_ALERT_STATE)
        now = datetime.now(timezone.utc)
        if state_path.exists():
            try:
                last = datetime.fromisoformat(
                    json.loads(state_path.read_text()).get("last_alert", "").replace("Z", "+00:00")
                )
                if now - last < timedelta(hours=AI_OUTAGE_ALERT_EVERY_HOURS):
                    return
            except Exception:
                pass  # unreadable state → alert anyway

        msg = (
            "⛔ <b>VJH: no AI opinion on a job</b>\n\n"
            "Every provider in the scoring chain (Gemini → Groq → Grok → OpenAI → "
            "Claude) failed or answered unreadably, so this job is held back "
            f"(capped at {AI_OUTAGE_SCORE_CAP:.0f}) instead of surfacing on keyword "
            "score alone.\n\n"
            f"First held this window: <b>{company}</b> — {title[:70]}\n\n"
            "Each later job is tried again; the journal line "
            "'AI analysis error' / 'JSON parse error' names the cause."
        )
        data = urllib.parse.urlencode({
            "chat_id": chat_id, "text": msg, "parse_mode": "HTML",
            "disable_web_page_preview": "true",
        }).encode()
        urllib.request.urlopen(
            urllib.request.Request(
                f"https://api.telegram.org/bot{token}/sendMessage", data=data
            ),
            timeout=10,
        ).read()

        state_path.parent.mkdir(exist_ok=True)
        state_path.write_text(json.dumps({"last_alert": now.isoformat()}))
        logger.info("📣 AI-outage alert sent to Telegram")
    except Exception as e:
        logger.warning(f"AI-outage alert failed (non-fatal): {e}")


class JobMatcher:
    """
    Match jobs to Elena's profile using DIMENSIONAL SCORING + BIAS COMPENSATION
    Based on Golden Roadmap v2 criteria with production tuning
    """
    
    # ─────────────────────────────────────────────────────────
    # DIMENSIONAL SCORING WEIGHTS (from Golden Roadmap v2)
    # ─────────────────────────────────────────────────────────
    DIMENSION_WEIGHTS = {
        "ai_product_ownership": 25,   # AI product experience
        "zero_to_one_autonomy": 25,   # 0→1 building, founding roles
        "fullstack_infra": 20,        # Full-stack, platform, infra
        "business_exposure": 15,      # GTM, strategy, product
        "bilingual_global": 5,        # Remote, international, EN/ES
        "web3_bonus": 10,             # Web3, crypto, blockchain
    }
    
    # ─────────────────────────────────────────────────────────
    # KEYWORD MAPS FOR EACH DIMENSION
    # ─────────────────────────────────────────────────────────
    DIMENSION_KEYWORDS = {
        "ai_product_ownership": {
            "high": ["ai product", "llm product", "ai engineer", "ml engineer", "ai solutions",
                     "machine learning", "nlp", "computer vision", "ai infrastructure",
                     "ai platform", "llm engineer", "ai systems", "solutions architect",
                     "applied ai", "ai researcher", "ai developer productivity", 
                     "developer productivity", "ai tooling", "llm tooling"],
            "medium": ["ai", "ml", "gpt", "claude", "openai", "anthropic", "llm", 
                       "neural", "deep learning", "transformer", "embedding", "langchain",
                       "rag", "agent", "chatbot", "developer experience", "dx"],
            "low": ["data science", "analytics", "automation", "data engineer"]
        },
        "zero_to_one_autonomy": {
            "high": ["founding engineer", "founding", "0-1", "zero to one", "first engineer",
                     "build from scratch", "greenfield", "staff engineer", "principal",
                     "technical lead", "tech lead", "lead engineer", "senior engineer",
                     "senior software", "staff software"],
            "medium": ["startup", "early stage", "seed", "series a", "small team",
                       "high autonomy", "ownership", "end-to-end", "full ownership",
                       "forward deployed", "fde"],
            "low": ["agile", "autonomous", "self-starter", "independent"]
        },
        "fullstack_infra": {
            "high": ["full-stack", "fullstack", "platform engineer", "infrastructure",
                     "backend", "frontend", "devops", "cloud architect", "solutions architect",
                     "distributed systems"],
            "medium": ["python", "typescript", "react", "node", "fastapi", "docker",
                       "kubernetes", "aws", "gcp", "postgresql", "api", "microservices",
                       "rest", "graphql"],
            "low": ["developer", "engineer", "software"]
        },
        "business_exposure": {
            "high": ["product manager", "product engineer", "gtm", "go-to-market",
                     "technical pm", "founder", "co-founder", "cto", "vp engineering",
                     "director", "head of"],
            "medium": ["product", "strategy", "growth", "revenue", "customer",
                       "stakeholder", "roadmap", "metrics", "kpi", "b2b", "enterprise"],
            "low": ["cross-functional", "collaborate", "business"]
        },
        "bilingual_global": {
            "high": ["remote", "global", "international", "distributed", "async",
                     "latam", "spanish", "bilingual", "multilingual"],
            "medium": ["worldwide", "anywhere", "flexible location", "timezone"],
            "low": ["hybrid", "wfh", "work from home"]
        },
        "web3_bonus": {
            "high": ["web3", "blockchain", "crypto", "defi", "dao", "smart contract",
                     "solidity", "ethereum", "polygon", "token"],
            "medium": ["decentralized", "nft", "wallet", "onchain"],
            "low": ["fintech", "digital assets"]
        }
    }
    
    def __init__(self):
        self.settings = get_settings()
        # THE switch for AI deep analysis (2026-08-18). It is NOT `self.ai`.
        # Scoring runs on the five-provider chain, so an absent Anthropic client no
        # longer means "no AI" — Claude is merely one leg, and the last one. Tests
        # that want deterministic keyword-only scoring set `ai_enabled = False`;
        # setting `ai = None` no longer disables anything, because that is exactly
        # the state (rotated/absent key) in which the chain must keep working.
        self.ai_enabled = True
        self.ai = None
        try:
            api_key = self.settings.anthropic_api_key
            if api_key:
                self.ai = Anthropic(api_key=api_key)
                logger.info("✅ AI Job Analyzer: Claude leg available; chain is primary")
            else:
                logger.info(
                    "ℹ️ AI Job Analyzer: no Anthropic key — scoring via chain "
                    "(OpenAI → Gemini → Groq → Grok)"
                )
        except Exception as e:
            logger.warning(f"⚠️ AI Job Analyzer: Anthropic client init failed ({e}); chain still active")
            self.ai = None
        self.founding_scorer = FoundingEngineerScorer()
    
    # ─────────────────────────────────────────────────────────
    # US ELIGIBILITY BLOCK (added 2026-03-29)
    # Elena is in Panama — not US-authorized. Any job that requires
    # US work authorization is a hard NO regardless of score.
    # Penalty: -60 (kills score below any threshold).
    # ─────────────────────────────────────────────────────────
    US_ONLY_KEYWORDS = [
        # Work authorization phrases
        "authorized to work in the united states",
        "authorized to work in the us",
        "us work authorization",
        "work authorization in the us",
        "legally authorized to work in the united states",
        "legally authorized to work in the us",
        "employment eligibility in the united states",
        "must have us work authorization",
        # Citizenship / status phrases
        "us citizens only",
        "us citizen or permanent resident",
        "us citizen or green card",
        "us permanent resident",
        "must be a us citizen",
        # Location requirement phrases
        "must be located in the us",
        "must be based in the us",
        "must reside in the us",
        "must be us-based",
        "us-based candidates only",
        "candidates must be in the us",
        "must be in the united states",
        "must reside in the united states",
        "located in the united states",
        # Sponsorship exclusions (they won't sponsor = Elena can't work there)
        "we do not offer visa sponsorship",
        "we are unable to sponsor",
        "cannot sponsor work visas",
        "no visa sponsorship",
        "visa sponsorship is not available",
        "not able to provide visa sponsorship",
    ]

    # ─────────────────────────────────────────────────────────
    # LATAM-FRIENDLY SIGNALS (added 2026-03-29)
    # Jobs that explicitly welcome candidates outside the US.
    # Strong signals (+8), medium signals (+4).
    # ─────────────────────────────────────────────────────────
    LATAM_FRIENDLY_STRONG = [
        "anywhere in the world",
        "open to candidates worldwide",
        "hire internationally",
        "global remote",
        "globally distributed",
        "no location requirements",
        "work from anywhere in the world",
        "fully distributed",
        "latam",
        "latin america",
        "south america",
        "central america",
        "americas timezone",
        "pan-american",
    ]
    LATAM_FRIENDLY_MEDIUM = [
        "work from anywhere",
        "worldwide",
        "async-first",
        "async first",
        "remote-first",
        "remote first",
        "distributed team",
        "fully remote",
        "100% remote",
        "international candidates",
        "global team",
        "open to all timezones",
        "americas",
    ]

    # ─────────────────────────────────────────────────────────
    # WRONG-ROLE PENALTY (added 2026-02-08)
    # Prevents applying to payroll, CAD, finance, logistics, etc.
    # This is the #1 reason the engine was sending garbage applications
    # ─────────────────────────────────────────────────────────
    WRONG_ROLE_TITLE_KEYWORDS = {
        # Finance / Accounting
        "payroll", "accountant", "accounting", "bookkeeper", "tax ",
        "financial analyst", "finance manager", "controller", "auditor",
        "accounts payable", "accounts receivable", "treasury",
        "equity management analyst", "management analyst", "equity analyst",
        "finance analyst", "investment analyst", "portfolio analyst",
        "compensation analyst", "billing analyst", "revenue analyst",
        # HR / People
        "recruiter", "recruiting", "talent acquisition", "people ops",
        "human resources", "hr manager", "hr business partner",
        "compensation", "benefits", "people & talent",
        # Sales / Marketing (non-AI)
        "sales representative", "account executive", "sales engineer",
        "sales manager", "business development representative", "bdr",
        "sdr", "sales director", "enablement manager",
        "gtm systems engineer", "revenue operations", "revops",
        "marketing operations", "salesforce developer", "crm administrator",
        # Legal
        "legal counsel", "paralegal", "compliance officer", "attorney",
        "corporate counsel", "regulatory",
        # Design (non-AI)
        "graphic designer", "visual designer", "cad engineer", "cad ",
        "interior designer", "ux writer",
        # Physical / Trades / Non-tech
        "logistics", "warehouse", "supply chain", "procurement",
        "facility", "maintenance", "electrician", "mechanic",
        "construction", "hvac", "plumber", "security officer",
        "physical security", "nurse", "doctor", "pharmacist",
        # Operations (non-tech)
        "operations manager", "operations coordinator",
        "office manager", "project coordinator",
        "customer support", "customer service",
        # Completely unrelated engineering
        "mechanical engineer", "civil engineer", "chemical engineer",
        "electrical engineer", "structural engineer",
        "hardware engineer", "pcb", "firmware",
        "solution cad", "physical design",
    }

    WRONG_ROLE_DESCRIPTION_KEYWORDS = {
        # Strong signals of non-AI/non-software roles
        "payroll processing", "general ledger", "journal entries",
        "tax compliance", "gaap", "ifrs", "audit procedures",
        "cad drawings", "autocad", "revit", "solidworks",
        "physical security", "access control systems", "cctv",
        "warehouse management", "forklift", "shipping",
        "cold calling", "quota", "pipeline management",
        "medical records", "patient care", "hipaa compliance",
    }

    # ─────────────────────────────────────────────────────────
    # ELENA'S ACTUAL DOMAIN (added 2026-02-08)
    # If the job title doesn't match ANY of these, it's "not my
    # lane" — still software, but not what Elena does (AI-assisted
    # product builder / applied LLM engineer / vibe coder).
    # ─────────────────────────────────────────────────────────
    MY_DOMAIN_TITLE_KEYWORDS = {
        # AI / ML / LLM — core identity
        "ai ", " ai", "artificial intelligence", "machine learning",
        "ml ", " ml", "llm", "nlp", "natural language",
        "deep learning", "neural", "generative",
        # Product / Fullstack / Founding — how she builds
        "product engineer", "fullstack", "full-stack", "full stack",
        "founding engineer", "founding", "staff engineer",
        "principal engineer", "solutions architect",
        # Applied / Platform roles she'd fit
        "applied", "platform engineer", "software engineer",
        "backend engineer", "frontend engineer",
        "technical lead", "tech lead", "engineering lead",
        "head of engineering", "cto",
        # Growth / Product roles with tech overlap
        "product manager", "growth engineer",
        "developer experience", "developer tools",
    }

    # Roles that ARE software but NOT Elena's domain
    # These get a lighter penalty (-20) — valid roles, just not her fit
    NOT_MY_LANE_TITLE_KEYWORDS = {
        "devops", "sre ", "site reliability",
        "devsecops", "secops", "security engineer",
        "network engineer", "systems administrator", "sysadmin",
        "database administrator", "dba",
        "qa engineer", "test engineer", "sdet", "quality assurance",
        "release engineer", "build engineer",
        "embedded engineer", "embedded software",
        "data analyst", "business analyst", "bi developer",
        "data scientist",  # Elena is an AI engineer/builder, not a data scientist
        "data warehouse", "etl developer",
        "salesforce developer", "sap ", "oracle developer",
        "erp ", "crm developer",
        "game developer", "game engineer", "unity ",
        "ios developer", "android developer", "mobile engineer",
    }

    # ─────────────────────────────────────────────────────────
    # WRONG-STACK KEYWORDS (added 2026-03-29)
    # Elena's stack: Python, TypeScript, Node.js, Claude, GPT.
    # A title containing only a wrong-stack language (Java, C#, .NET,
    # Go, Ruby, PHP, Rust) without any AI/LLM qualifier means the role
    # is outside her technical lane → -15 penalty.
    # Rescue: if "ai", "llm", "machine learning" appear in description,
    # the penalty is waived (e.g. "Java AI Platform Engineer").
    # ─────────────────────────────────────────────────────────
    WRONG_STACK_TITLE_KEYWORDS = [
        " java", "java ", ",java", "java,",   # "Java Developer", "Staff Engineer, Java"
        ".net", "c# ", " c#", "dotnet",       # C# / .NET roles
        "ruby on rails", "rails developer",
        "php developer", "laravel",
        "golang", " go developer", "go engineer",
        "rust developer", "rust engineer",
        "cobol", "mainframe",
        "android developer", "kotlin developer",
        "ios developer", "swift developer",
    ]

    # ─────────────────────────────────────────────────────────
    # IT OUTSOURCER PENALTY (added 2026-03-29)
    # Staff-augmentation / body-shop firms. They post hundreds of
    # generic roles. Elena's founder pitch doesn't land here.
    # Penalty: -10 applied in bias_compensation.
    # ─────────────────────────────────────────────────────────
    IT_OUTSOURCER_COMPANIES = {
        "nagarro", "infosys", "wipro", "tcs", "cognizant",
        "hcl", "hcl technologies", "accenture", "capgemini",
        "tech mahindra", "mphasis", "hexaware", "niit",
        "ltimindtree", "l&t infotech", "mindtree",
        "epam", "luxoft", "globant", "softserve",
        "endava", "ness technologies", "cgi group",
        "dxc technology", "unisys", "atos",
        "gainwell", "gainwell technologies",  # healthcare IT outsourcer
        "conduent", "xerox", "convergys",
    }

    def _wrong_role_penalty(self, job: JobPosting) -> Tuple[float, Optional[str]]:
        """
        Check if job is wrong for Elena (AI product builder / applied LLM engineer).

        Three levels:
        1. Obviously wrong (payroll, CAD, etc.) → -40
        2. Software but not her lane (DevOps, QA, DBA, etc.) → -20
        3. Software but no AI/product signal in title → -15

        Returns (penalty, reason). Returns (0, None) if job seems fine.
        """
        title = (getattr(job, 'title', '') or '').lower()
        description = (getattr(job, 'description', '') or '').lower()

        # ── Level 0: US-only eligibility block ──
        # Elena is in Panama. US work authorization required = hard discard.
        # Check description only — titles never contain this language.
        for kw in self.US_ONLY_KEYWORDS:
            if kw in description:
                return -60, f"-60_us_only_eligibility({kw[:40]})"

        # ── Level 1: Obviously wrong (non-tech roles) ──
        for kw in self.WRONG_ROLE_TITLE_KEYWORDS:
            if kw in title:
                return -40, f"-40_wrong_role_title({kw.strip()})"

        # Check description for strong non-tech signals (require 2+ matches)
        desc_matches = [kw for kw in self.WRONG_ROLE_DESCRIPTION_KEYWORDS if kw in description]
        if len(desc_matches) >= 2:
            return -30, f"-30_wrong_role_desc({','.join(desc_matches[:2])})"

        # ── Level 2: Software but not Elena's lane ──
        for kw in self.NOT_MY_LANE_TITLE_KEYWORDS:
            if kw in title:
                # Exception: if description mentions AI/LLM heavily, it might
                # still be relevant (e.g. "DevOps for our AI platform")
                ai_in_desc = sum(1 for w in ["ai ", " ai", "llm", "machine learning",
                                              "ml ", "generative", "language model"]
                                 if w in description)
                if ai_in_desc >= 2:
                    return 0, None  # AI-heavy DevOps/SRE — could be relevant
                return -20, f"-20_not_my_lane({kw.strip()})"

        # ── Level 2b: Wrong stack (Java, C#, .NET, Go, PHP, Ruby, Rust) ──
        # Elena's stack is Python / TypeScript / Node.js.
        # A title that contains only a wrong-stack language keyword — with no
        # AI/LLM rescue signal in the description — is outside her lane.
        for kw in self.WRONG_STACK_TITLE_KEYWORDS:
            if kw in title:
                ai_rescue = sum(1 for w in ["ai", "llm", "machine learning",
                                            "ml", "generative", "language model",
                                            "nlp", "deep learning", "neural"]
                                if w in description)
                if ai_rescue >= 2:
                    return 0, None  # e.g. "Java AI Platform Engineer" with heavy AI JD
                return -15, f"-15_wrong_stack({kw.strip()})"

        # ── Level 3: Title has no signal of Elena's domain at all ──
        # e.g. "Senior Engineer" with no AI/product/fullstack qualifier
        has_domain_signal = any(kw in title for kw in self.MY_DOMAIN_TITLE_KEYWORDS)
        if not has_domain_signal:
            # Check if description saves it (mentions AI/LLM heavily)
            ai_in_desc = sum(1 for w in ["ai ", " ai", "llm", "machine learning",
                                          "ml ", "generative", "language model",
                                          "claude", "gpt", "openai", "anthropic",
                                          "langchain", "prompt engineering"]
                             if w in description)
            if ai_in_desc >= 2:
                return 0, None  # Title is generic but job is clearly AI
            if ai_in_desc == 1:
                return -10, f"-10_weak_domain_signal"
            return -15, f"-15_no_domain_match_in_title"

        return 0, None

    def apply_bias_compensation(self, base_score: float, job: JobPosting) -> Tuple[float, List[str]]:
        """
        Post-process score with evidence-based adjustments
        
        CRITICAL: This is ADDITIVE ONLY - does not change base scoring logic
        Ensures no regression, auditable adjustments, reversible tuning
        
        Returns: (adjusted_score, list of adjustments made)
        """
        score = base_score
        adjustments = []
        
        # Extract job data safely
        title = (getattr(job, 'title', '') or '').lower()
        description = (getattr(job, 'description', '') or '').lower()
        
        # ──────────────────────────────────────────────────────
        # 0. WRONG ROLE PENALTY (added 2026-02-08)
        # Must run FIRST - prevents payroll/CAD/logistics applications
        # ──────────────────────────────────────────────────────
        penalty, penalty_reason = self._wrong_role_penalty(job)
        if penalty < 0:
            score += penalty  # penalty is negative
            adjustments.append(penalty_reason)
            logger.info(f"🚫 [{getattr(job, 'company', '?')}] WRONG ROLE penalty: {penalty_reason} | {title[:50]}")
        company_size = getattr(job, 'company_size', '')
        source = getattr(job, 'source', '')
        company = getattr(job, 'company', '')

        # ──────────────────────────────────────────────────────
        # 0b. IT OUTSOURCER PENALTY (-10) (added 2026-03-29)
        # Staff-augmentation / body-shop firms. They post hundreds of
        # generic "Staff Engineer" or "Principal Java" roles. Elena's
        # founder/AI-builder pitch doesn't land here; removing from
        # consideration saves application budget.
        # ──────────────────────────────────────────────────────
        company_lower = company.lower()
        if any(firm in company_lower for firm in self.IT_OUTSOURCER_COMPANIES):
            score -= 10
            adjustments.append("-10_it_outsourcer")
            logger.info(f"🏭 [{company}] IT outsourcer penalty applied")

        # ──────────────────────────────────────────────────────
        # 1. SENIOR ROLE BONUS (+4)
        # Rationale: Elena has 10y experience, CEO background
        # ──────────────────────────────────────────────────────
        senior_keywords = ["staff", "principal", "senior", "lead", "head of", "director"]
        if any(kw in title for kw in senior_keywords):
            score += 4
            adjustments.append("+4_senior_role")
        
        # ──────────────────────────────────────────────────────
        # 2. AI DEVELOPER PRODUCTIVITY BONUS (+5)
        # Rationale: Elena's core expertise (5 AIPAs, dev tools)
        # ──────────────────────────────────────────────────────
        # 2026-07-29: bare "agents" REMOVED. As a substring it hit "insurance
        # agents", "support agents", "field agents", and every employer blurb that
        # merely mentioned agents — handing +5 to roles where Elena would write
        # manual backend Python all day. Replaced with phrases that only appear
        # when agent work is actually the subject.
        productivity_keywords = [
            "ai developer productivity",
            "developer productivity",
            "internal ai",
            "dx",
            "developer experience",
            "llm tooling",
            "ai tooling",
            "ai agent",             # "AI agent(s)" — specific, not any old "agents"
            "agentic",
            "multi-agent",
            "agent framework",
            "agent orchestration",
            "llm agent",
            "automation platform",
            "developer tools",
            "ai platform",
            "internal tools"
        ]
        # Word-boundary matching (see _kw_hit) — "dx" no longer matches inside words.
        if any(_kw_hit(kw, description) for kw in productivity_keywords):
            score += 5
            adjustments.append("+5_ai_productivity")
        
        # ──────────────────────────────────────────────────────
        # 3. SMALL COMPANY BONUS (+3)
        # Rationale: Founding engineer targets (1-200 people)
        # ──────────────────────────────────────────────────────
        if company_size in ["1-10", "11-50", "51-200"]:
            score += 3
            adjustments.append("+3_small_company")
        
        # Alternative: Check for startup indicators in description
        startup_indicators = ["seed", "series a", "early stage", "startup", "founding team"]
        if not company_size and any(ind in description for ind in startup_indicators):
            score += 3
            adjustments.append("+3_startup_stage")
        
        # ──────────────────────────────────────────────────────
        # 4. HIGH-QUALITY SOURCE BONUS (+3)
        # Rationale: YC/HN have better signal than generic boards
        # ──────────────────────────────────────────────────────
        quality_sources = ["yc_workatastartup", "hackernews", "hn"]
        if source in quality_sources or any(qs in source.lower() for qs in quality_sources):
            score += 3
            adjustments.append("+3_quality_source")
        
        # ──────────────────────────────────────────────────────
        # 5. DISTRIBUTED SYSTEMS / INFRA BONUS (+3)
        # Rationale: Elena's background (scalability, architecture)
        # ──────────────────────────────────────────────────────
        infra_keywords = ["distributed systems", "infrastructure", "platform", "scalability"]
        if any(kw in description for kw in infra_keywords):
            score += 3
            adjustments.append("+3_infra_platform")
        
        # ──────────────────────────────────────────────────────
        # 6. YC COMPANY BONUS (+2)
        # Rationale: YC companies are pre-vetted, high-growth
        # ──────────────────────────────────────────────────────
        yc_companies = [
            "anthropic", "stripe", "databricks", "retool", "webflow",
            "airtable", "brex", "mercury", "ramp", "vanta", "deel",
            "vercel", "linear", "posthog", "supabase"
        ]
        if company.lower() in yc_companies:
            score += 2
            adjustments.append("+2_yc_company")
        
        # ──────────────────────────────────────────────────────
        # 7. PERSONAL AI BOOST (+5 to +15) (added 2026-02-08)
        # Elena's actual expertise: companion AI, voice, memory, tutor
        # ──────────────────────────────────────────────────────
        personal_ai_high = [
            "companion", "coach", "tutor", "emotional ai", "empathy",
            "memory system", "persistent memory", "voice agent",
            "conversational ai", "personal ai", "personal assistant ai",
            "language learning", "mental health", "wellness",
        ]
        personal_ai_medium = [
            "langchain", "prompt engineering", "evals", "safety",
            "alignment", "guardrails", "whatsapp", "telegram",
            "tts", "text-to-speech", "speech", "multimodal",
            "chatbot", "dialogue", "mcp",
        ]
        personal_ai_companies = [
            "character.ai", "replika", "inflection", "hume",
            "duolingo", "quizlet", "khan academy", "woebot",
            "personal.ai", "pi.ai",
        ]
        combined_text = f"{title} {description}"
        high_hits = sum(1 for kw in personal_ai_high if kw in combined_text)
        med_hits = sum(1 for kw in personal_ai_medium if kw in combined_text)
        company_name = (getattr(job, 'company', '') or '').lower()
        is_personal_ai_co = any(c in company_name for c in personal_ai_companies)

        personal_boost = 0
        if high_hits >= 3 or (high_hits >= 1 and is_personal_ai_co):
            personal_boost = 15
        elif high_hits >= 1 or med_hits >= 3:
            personal_boost = 10
        elif med_hits >= 1 or is_personal_ai_co:
            personal_boost = 5

        if personal_boost > 0:
            score += personal_boost
            adjustments.append(f"+{personal_boost}_personal_ai_fit")

        # ──────────────────────────────────────────────────────
        # 8. LATAM-FRIENDLY BOOST (+4 / +8) (added 2026-03-29)
        # Elena is in Panama. Jobs that explicitly welcome international
        # / LATAM candidates get prioritised — they're the ones she
        # can actually accept an offer from.
        # ──────────────────────────────────────────────────────
        combined = f"{title} {description}"
        latam_strong_hits = sum(1 for kw in self.LATAM_FRIENDLY_STRONG if kw in combined)
        latam_medium_hits = sum(1 for kw in self.LATAM_FRIENDLY_MEDIUM if kw in combined)

        latam_boost = 0
        if latam_strong_hits >= 1:
            latam_boost = 8
        elif latam_medium_hits >= 2:
            latam_boost = 4

        if latam_boost > 0:
            score += latam_boost
            adjustments.append(f"+{latam_boost}_latam_friendly")

        # Cap at 100
        score = min(score, 100)
        # Floor at 0
        score = max(score, 0)
        
        # ──────────────────────────────────────────────────────
        # TRANSPARENT LOGGING
        # ──────────────────────────────────────────────────────
        if adjustments:
            adjustment_summary = ", ".join(adjustments)
            total_bonus = sum([int(adj.split('_')[0].replace('+', '')) for adj in adjustments])
            logger.info(
                f"🔧 [{company}] Score adjusted: "
                f"{base_score:.0f} → {score:.0f} (+{total_bonus}) "
                f"[{adjustment_summary}]"
            )
        
        return score, adjustments
    
    def calculate_match_score(self, profile: Profile, job: JobPosting) -> Tuple[float, List[str]]:
        """
        Calculate match score using HYBRID approach + BIAS COMPENSATION:
        1. Fast keyword-based dimensional scoring (always runs)
        2. Deep AI analysis via Claude (for jobs scoring 50+)
        3. Post-process with bias compensation (evidence-based adjustments)
        
        Returns: (final_score 0-100, list of reasons)
        """
        company = getattr(job, 'company', 'Unknown')
        title = getattr(job, 'title', '')
        
        # ══════════════════════════════════════════════════════
        # PHASE 1: Fast dimensional scoring (keyword-based)
        # ══════════════════════════════════════════════════════
        dimensional_score, dimensional_reasons = self._dimensional_score(job)
        
        # Get founding engineer bonus
        founding_score = 0
        strengths = []
        try:
            founding_score, strengths, talking_points = self.founding_scorer.calculate_founding_fit_score(job, profile)
            job.talking_points = talking_points
        except Exception as e:
            logger.debug(f"Founding scorer error: {e}")
        
        # Calculate preliminary score
        BASE_SCORE = 40.0
        dimensional_bonus = max(0, dimensional_score - BASE_SCORE)
        founding_contribution = founding_score * 0.2
        
        preliminary_score = BASE_SCORE + (dimensional_bonus * 0.8) + founding_contribution
        preliminary_score = min(preliminary_score, 100)
        
        # ══════════════════════════════════════════════════════
        # PHASE 2: Deep AI analysis (only for promising jobs)
        # ══════════════════════════════════════════════════════
        ai_score = None
        ai_reasons = []
        ai_attempted = False      # did we actually try to get an AI opinion?
        ai_unavailable = False    # tried and got nothing back (outage / quota / parse fail)

        # ── AI GATE: skip deep analysis if wrong-role penalty is strong ──
        # A -20 or worse penalty means _wrong_role_penalty() already fired for
        # wrong lane / wrong stack / US-only. Claude would just add 25-45 pts
        # and push the job above AUTO_APPLY threshold — exactly the bug that
        # caused Deel Payroll/Logistics/etc. applications in Jan-Mar 2026.
        early_penalty, _ = self._wrong_role_penalty(job)
        ai_gate_open = early_penalty > -20  # True only for clean or mild-penalty jobs

        # `self.ai_enabled`, NOT `self.ai` (2026-08-18). Scoring runs on the
        # five-provider chain, not on an Anthropic client — gating it on `self.ai`
        # meant an absent/rotated ANTHROPIC_API_KEY silently disabled AI scoring
        # for every job while four healthy providers sat unused.
        if USE_AI_DEEP_ANALYSIS and self.ai_enabled and preliminary_score >= 50 and ai_gate_open:
            ai_attempted = True
            try:
                ai_result = self._ai_deep_analysis(profile, job)
                if ai_result:
                    ai_score = ai_result.get('score', 0)
                    ai_reasons = ai_result.get('reasons', [])

                    # Log AI analysis
                    logger.info(f"🧠 AI Analysis for {company}: {ai_score}/100")
            except Exception as e:
                logger.warning(f"AI analysis failed for {company}: {e}")

            # _ai_deep_analysis swallows its own errors and returns None (Claude 400 →
            # Groq 429 → "AI analysis error: ..."), so a None here IS the outage signal.
            if ai_score is None:
                ai_unavailable = True
                logger.warning(
                    f"⛔ [{company}] AI deep analysis returned NO score "
                    f"(provider outage / quota) — this job will be held back, not "
                    f"scored on keywords alone"
                )
        elif not ai_gate_open:
            logger.info(f"🚧 [{company}] AI gate closed (wrong-role penalty {early_penalty}) — skipping Claude analysis")
        
        # ══════════════════════════════════════════════════════
        # PHASE 3: Combine scores - CALIBRATED FOR REAL RESULTS
        # ══════════════════════════════════════════════════════
        if ai_score is not None:
            # NO FLOOR by default (AI_SCORE_FLOOR=0). The old max(ai_score, 50) existed
            # to "prevent AI from completely tanking a good keyword match" — but a low AI
            # score is the most informed signal in the pipeline, and rewriting Claude's
            # 45 → 50 is exactly how Appspring reached human_review on Jul 28 2026.
            ai_score_adjusted = max(ai_score, AI_SCORE_FLOOR)

            # Trust keyword matching more for strong preliminary scores
            if preliminary_score >= 65:
                # 75% keyword, 25% AI for strong keyword matches
                combined_score = (preliminary_score * 0.75) + (ai_score_adjusted * 0.25)
            else:
                # 65% keyword, 35% AI for weaker keyword matches
                combined_score = (preliminary_score * 0.65) + (ai_score_adjusted * 0.35)
            
            all_reasons = ai_reasons[:3] + dimensional_reasons[:2] + strengths[:2]
        else:
            combined_score = preliminary_score
            all_reasons = dimensional_reasons + strengths[:2]
        
        combined_score = min(combined_score, 100)
        
        # ══════════════════════════════════════════════════════
        # PHASE 4: BIAS COMPENSATION (NEW - PRODUCTION v3.0)
        # ══════════════════════════════════════════════════════
        final_score, adjustments = self.apply_bias_compensation(combined_score, job)

        # ══════════════════════════════════════════════════════
        # PHASE 4b: AI-TRUST CLAMPS (added 2026-07-29)
        # Must run AFTER bias compensation — those bonuses are precisely what used
        # to push AI-vetoed and AI-blind jobs up into the actionable bands.
        # ══════════════════════════════════════════════════════
        if ai_unavailable:
            if final_score > AI_OUTAGE_SCORE_CAP:
                logger.warning(
                    f"⛔ [{company}] AI-OUTAGE-BLOCK: no AI opinion available — "
                    f"keyword+bonus score {final_score:.0f} capped to "
                    f"{AI_OUTAGE_SCORE_CAP:.0f}. 'No opinion' is not 'good fit'. "
                    f"| {title[:50]}"
                )
                final_score = AI_OUTAGE_SCORE_CAP
                all_reasons.insert(0, "⛔ Held back: AI deep analysis unavailable (provider outage)")
            _alert_ai_outage(company, title)
        elif ai_score is not None and ai_score < AI_LOW_FIT_VETO and final_score > AI_VETO_SCORE_CAP:
            logger.info(
                f"🚫 [{company}] AI-LOW-FIT VETO: deep analysis scored {ai_score:.0f} "
                f"(< {AI_LOW_FIT_VETO:.0f}) — capping {final_score:.0f} → "
                f"{AI_VETO_SCORE_CAP:.0f} | {title[:50]}"
            )
            final_score = AI_VETO_SCORE_CAP
            all_reasons.insert(0, f"🚫 AI deep analysis says poor fit ({ai_score:.0f}/100)")

        # Add adjustment notes to reasons if significant
        if adjustments and final_score >= 60 and (final_score - combined_score) > 0:
            bonus = final_score - combined_score
            all_reasons.insert(0, f"🎯 Adjusted +{bonus:.0f} pts for Elena's profile fit")

        # ══════════════════════════════════════════════════════
        # PHASE 5: Priority flagging
        # ══════════════════════════════════════════════════════
        if final_score >= 75:
            all_reasons.insert(0, "🚨 HIGH PRIORITY - APPLY IMMEDIATELY!")
        elif final_score >= 65:
            all_reasons.insert(0, "⭐ STRONG MATCH - AUTO-APPLY")
        elif final_score >= 60:
            all_reasons.insert(0, "✅ GOOD MATCH - AUTO-APPLY")
        elif final_score >= 58:
            all_reasons.insert(0, "🤝 OUTREACH CANDIDATE - Find founder")
        elif final_score >= 55:
            all_reasons.insert(0, "📋 REVIEW QUEUE - Human decision")
        
        # Final comprehensive log
        # ai=... makes the AI's contribution auditable straight from journalctl:
        # a number, OUTAGE (tried, got nothing), or skipped (never attempted).
        _ai_state = (
            f"{ai_score:.0f}" if ai_score is not None
            else "OUTAGE" if ai_unavailable
            else "skipped" if not ai_attempted
            else "none"
        )
        logger.info(
            f"📊 [{company}] FINAL SCORE: {final_score:.0f} "
            f"(base: {combined_score:.0f}, prelim: {preliminary_score:.0f}, ai: {_ai_state}) "
            f"| {title[:50]}"
        )
        
        return final_score, all_reasons
    
    def _ai_deep_analysis(self, profile: Profile, job: JobPosting) -> Optional[Dict]:
        """
        Deep AI analysis via the five-provider chain (OpenAI → Gemini → Groq → Grok
        → Claude, see llm_chain.PROFILE_SCORING).

        Only called for jobs that passed preliminary screening (score >= 50).
        Returns None ONLY when every provider failed — the caller treats that as a
        genuine outage and clamps the job rather than trusting keywords alone.
        """
        if not getattr(self, 'ai_enabled', True):
            return None

        result_text = ""
        try:
            title = getattr(job, 'title', '') or ''
            company = getattr(job, 'company', '') or ''
            description = getattr(job, 'description', '') or ''
            location = getattr(job, 'location', '') or 'Remote'
            remote = getattr(job, 'remote_allowed', True)
            requirements = getattr(job, 'requirements', []) or []
            
            # Truncate description to save tokens
            desc_truncated = description[:2000] if len(description) > 2000 else description
            req_text = '\n'.join([f"  • {r}" for r in requirements[:8]])
            
            # 2026-09-16: lanes rendered from src/core/target_lanes.py — the SAME block the
            # LLM judge embeds, so the scorer and the judge cannot disagree about which roles
            # are hers. This prompt had said "THREE lanes" since 2026-07-30, never received AI
            # product management (2026-08-05) or AI executive support (2026-08-18), and still
            # paid +15 for Staff/Principal engineer titles — the shape she rejects.
            # 2026-10-06: the "+20 target lanes" bullet below hand-wrote the lane names, so when
            # Elena dropped the evaluation lane on 6 Oct it still paid +20 for it and never named
            # creative AI — the scorer and the judge disagreeing, the drift this block exists to
            # prevent. The names are now rendered from target_lanes too, same letters as the judge.
            # 2026-12-15 (Elena: "make these components serve my goals of being hired/contracted with
            # my actual skills"): this prompt still paid +25 Founding Engineer / +20 AI/ML Product
            # Engineer and called AI leadership a lane. A deep-analysis score under 50 caps the job at
            # 54, below the LangGraph discard line of 55, so it never reached the judge: production log,
            # "Retail Operations AI Training Specialist — Model Evaluation (Contract)" scored 54. Now it
            # scores her Outlook skills and lanes, counts contract and hourly work equally, judges an
            # hourly rate as a rate, and names the seats she ruled out. corrects: "AI leadership (Chief AI
            # Officer, Head / VP / Director of AI) IS a lane" — was true until 15 Dec, now ruled out.
            from ..core.target_lanes import (render_coding_rule_for_prompt, render_lane_names_for_prompt,
                                             render_lanes_for_prompt)
            lanes_text = render_lanes_for_prompt(indent="  ")
            coding_rule = render_coding_rule_for_prompt(indent="     ")   # the judge's own (iv) text
            lane_names = render_lane_names_for_prompt()

            prompt = f"""Analyze this job posting against Elena's profile. Return a JSON score and reasons.

ELENA'S PROFILE:
- AI-augmented operator and implementation lead: twelve live AI systems designed, shipped and
  run as the named owner for eighteen months (agents, automation pipelines, CRM automation, a
  public AI-visibility API)
- Seven years as Deputy CEO & Chief Legal Officer — board-level digital transformation
- Her skills (Professional Outlook): framing an unclear problem and its metric; mapping
  workflows; choosing AI vs rule vs human approval; directing AI agents as the named owner;
  judging quality; operating and fixing silent failures; CRM / pipeline operations; AI-search
  visibility (GEO); creative AI film production; executive and legal work
- She runs Make.com, n8n and Zapier automations in production HERSELF, wires APIs, webhooks
  and JSON, integrates LLM APIs, and versions her work in PUBLIC GitHub repositories. Her AI
  agents (Claude Code, Cursor) write the code inside them; she directs, reviews and owns it.
  Her only two interviews were "AI Automation Engineer" postings: building and running
  automations with these tools IS her work
- Based in Panama (LATAM, UTC-5); needs FULLY REMOTE, LATAM-open, >= $3,000 USD/month or
  >= $18.75 USD/hour. Full-time, contract, fractional and hourly work count EQUALLY

ELENA'S TARGET LANES (the same list the LLM judge uses):
{lanes_text}
  NOT a fit: pure ML/AI research, ML engineering focused on training models, quota-carrying
  sales, recruiting, HR, a lawyer's seat, finance, generic marketing, devrel, data entry or
  labeling with no domain expertise, and NON-AI executive leadership. A DOMAIN-EXPERT AI
  training / evaluation gig in law, executive or business judgement, or Russian-English IS a lane.
  The seats she ruled out on 15 Dec 2026 are removed by title BEFORE this step (fit_gate), so
  every title you see here is one she may want: judge what the posting ASKS, never the title.

JOB:
Title: {title}
Company: {company}
Location: {location}
Remote: {remote}
Description: {desc_truncated}
Requirements:
{req_text}

SCORING CRITERIA (start at 60 for AI roles, adjust):
BASE: 60 (for AI/ML roles) or 50 (for other engineering)

POSITIVE (add points):
+20: Squarely in ANY ONE of her target lanes above —
     {lane_names}.
     All are equal; none is a side quest.
+15: The work uses her skills above (implementation, adoption, automation design, operations,
     consulting, quality judgement, GEO, creative AI, executive work) — full-time, contract,
     fractional or hourly alike
+15: Domain-expert AI training / evaluation in law, executive / business, or Russian-English
+10: Fully remote AND open to LATAM / worldwide (she can actually hold the job)
+10: States pay at or above $3,000 USD/month, or an hourly rate at or above $18.75 (judge the
     RATE, never rate x part-time hours)
+10: Startup or small team (under 50 people)
+10: High autonomy / ownership emphasized
+5: Remote-friendly

NEGATIVE (subtract points - BE CONSERVATIVE):
-25: Core requirement is hand-written code: years of professional software engineering, strong /
     expert Python or TypeScript as a must, a required CS degree, or a leetcode / live-coding test.
{coding_rule}
(Never subtract for "N+ years of experience" in general, management, product or AI work —
 her seven executive years plus AI building meet it. Only years of hand-coding count against.)
-10: Big corp (Google, Meta, Microsoft, Amazon, Databricks) - they still pay well!
-15: Junior/Entry level
-10: Pure research / PhD required
-10: Maintenance-focused role
-5: Large engineering team (100+ engineers)

IMPORTANT: Be generous with AI implementation, adoption, automation, operations, consulting and
strategy roles, domain-expert AI training gigs and AI-qualified executive support — full-time,
contract, fractional or hourly — seven years in the C-suite plus twelve live AI systems fit them.
Do not reward a title for containing "Founding", "Staff", "Principal" or "Engineer" on its own.

Return ONLY valid JSON (no markdown):
{{"score": <0-100>, "reasons": ["reason1", "reason2", "reason3"], "recommendation": "apply|maybe|skip", "fit_summary": "one sentence"}}"""

            # FIVE-PROVIDER WATERFALL, ENTERED DIRECTLY (2026-08-18).
            #
            # This used to be call_claude_sync(self.ai, model="claude-sonnet-4-5…"),
            # i.e. Claude-primary with the chain reachable only as Claude's exception
            # handler. Two consequences, both paid for on 2026-08-18:
            #   1. Claude is 400 credit-exhausted, so EVERY scored job bought a
            #      guaranteed-failing round trip before any working provider was tried.
            #   2. The whole chain hung off `self.ai` — an Anthropic client. No key, no
            #      client, no scoring at all: _ai_deep_analysis returned None, the
            #      outage clamp capped every job to 54, and lead flow went to zero
            #      without a single error in the log.
            # The waterfall is the primary path now. Claude is one leg of it (last, in
            # PROFILE_SCORING), so restoring credits revives it with no code change.
            from src.utils.llm_chain import PROFILE_SCORING, complete as _chain_complete

            result_text, _chain_errors = _chain_complete(
                [{"role": "user", "content": prompt}],
                # 500 cut a reply mid-string on 2026-11-01 (Discord, first answer in the
                # chain): a thinking model spends part of the budget before the JSON.
                max_tokens=1000,
                order=PROFILE_SCORING,
            )
            result_text = (result_text or "").strip()
            if not result_text:
                # Genuine outage: every provider failed. Name them — "no opinion" is a
                # real state the caller must clamp on, but it must never be silent.
                raise RuntimeError(
                    "all providers failed: " + ("; ".join(_chain_errors) or "none attempted")
                )
            
            # Extract JSON from response
            if "```json" in result_text:
                result_text = result_text.split("```json")[1].split("```")[0].strip()
            elif "```" in result_text:
                result_text = result_text.split("```")[1].split("```")[0].strip()
            
            # Handle potential JSON issues
            result_text = result_text.strip()
            if not result_text.startswith('{'):
                # Try to find JSON object
                start = result_text.find('{')
                end = result_text.rfind('}') + 1
                if start >= 0 and end > start:
                    result_text = result_text[start:end]
            
            result = json.loads(result_text)
            
            # Validate result
            score = float(result.get('score', 0))
            reasons = result.get('reasons', [])
            
            if not reasons:
                reasons = [result.get('fit_summary', 'AI analyzed this role')]
            
            # Add recommendation to reasons
            rec = result.get('recommendation', 'maybe')
            if rec == 'apply':
                reasons.insert(0, "🤖 AI: Strong fit - APPLY")
            elif rec == 'skip':
                reasons.insert(0, "🤖 AI: Poor fit")
            else:
                reasons.insert(0, "🤖 AI: Moderate fit")
            
            return {
                'score': score,
                'reasons': reasons,
                'recommendation': rec,
            }
            
        except json.JSONDecodeError as e:
            # 2026-11-01: a provider ANSWERED but its JSON was cut off, and returning None
            # here sent "AI deep analysis is DOWN" — an outage that was not one. "score"
            # is the first field, so a cut-off reply usually still carries it: keep it.
            m = re.search(r'"score"\s*:\s*(\d{1,3}(?:\.\d+)?)', result_text or "")
            if m:
                rec_m = re.search(r'"recommendation"\s*:\s*"(apply|maybe|skip)"', result_text)
                rec = rec_m.group(1) if rec_m else 'maybe'
                label = {"apply": "Strong fit - APPLY", "skip": "Poor fit"}.get(rec, "Moderate fit")
                logger.warning(f"AI analysis reply was cut off ({e}); its score {m.group(1)} kept")
                return {
                    'score': min(float(m.group(1)), 100.0),
                    'reasons': [f"🤖 AI: {label}", "AI reply was cut off; its score was kept"],
                    'recommendation': rec,
                }
            logger.warning(f"AI analysis JSON parse error (unreadable reply, not an outage): {e}")
            return None
        except Exception as e:
            logger.warning(f"AI analysis error: {e}")
            return None
    
    def _dimensional_score(self, job: JobPosting) -> Tuple[float, List[str]]:
        """
        Score job against Elena's 6 dimensions from Golden Roadmap
        
        Returns: (score 0-100, dimension breakdown)
        
        BASE SCORE: 40 points (job passed career gate = has some relevance)
        DIMENSIONAL: Up to 60 additional points
        """
        # Safely extract job text
        try:
            title = getattr(job, 'title', '') or ''
            description = getattr(job, 'description', '') or ''
            company = getattr(job, 'company', '') or ''
            job_text = f"{title} {description} {company}".lower()
        except Exception as e:
            logger.warning(f"Error extracting job data: {e}")
            job_text = str(job).lower() if job else ""
        
        # BASE SCORE: 40 points for passing career gate
        base_score = 40.0
        
        scores: Dict[str, float] = {}
        reasons: List[str] = []
        
        # If job_text is too short, log warning and use base score
        if len(job_text) < 50:
            logger.debug(f"⚠️ Short job text ({len(job_text)} chars): {title[:30]}...")
            reasons.append("📋 Passed career gate (limited data)")
            return base_score, reasons
        
        for dimension, weight in self.DIMENSION_WEIGHTS.items():
            keywords = self.DIMENSION_KEYWORDS.get(dimension, {})
            
            # Check keyword matches
            high_matches = [kw for kw in keywords.get("high", []) if kw in job_text]
            medium_matches = [kw for kw in keywords.get("medium", []) if kw in job_text]
            low_matches = [kw for kw in keywords.get("low", []) if kw in job_text]
            
            # Calculate dimension score (scale to 60% of weight since base=40)
            if high_matches:
                dim_score = weight * 0.6  # 60% of weight (max dimensional = 60)
                reasons.append(f"✅ {dimension.replace('_', ' ').title()}: {', '.join(high_matches[:2])}")
            elif medium_matches:
                dim_score = weight * 0.4  # 40% of weight
                if len(medium_matches) >= 3:
                    dim_score = weight * 0.5  # 50% if multiple
                reasons.append(f"✓ {dimension.replace('_', ' ').title()}: {', '.join(medium_matches[:2])}")
            elif low_matches:
                dim_score = weight * 0.2  # 20% of weight
            else:
                dim_score = 0
            
            scores[dimension] = dim_score
        
        # Calculate total: BASE + DIMENSIONAL
        dimensional_score = sum(scores.values())
        total_score = base_score + dimensional_score
        
        # Cap at 100
        total_score = min(total_score, 100)
        
        # If no reasons, add base reason
        if not reasons:
            reasons.append("📋 Passed career gate filters")
        
        # Log for debugging (only INFO level for visibility)
        if total_score >= 60:
            logger.info(f"🎯 MATCH ({total_score:.0f}): {company} - {title[:40]}")
        
        return total_score, reasons
    
    def _basic_match_score(self, profile: Profile, job: JobPosting) -> Tuple[float, List[str]]:
        """
        FALLBACK: Simple keyword matching when dimensional scoring fails
        Uses base score of 40 + bonuses
        """
        score = 40.0  # Base for jobs that passed gate
        reasons = []
        
        job_text = (job.title + " " + job.description).lower()
        
        # PRIMARY ROLE MATCH (+25 max)
        primary_roles = {
            'founding engineer': 25, 'founding': 23,
            'ai engineer': 22, 'ai product manager': 22, 'llm engineer': 22,
            'staff engineer': 20, 'principal engineer': 20,
            'technical lead': 18, 'tech lead': 18,
            'full-stack': 15, 'product engineer': 15,
            'ml engineer': 15, 'software engineer': 12
        }
        
        for keyword, points in primary_roles.items():
            if keyword in job_text:
                score += points
                reasons.append(f"✅ Role: {keyword.title()}")
                break
        
        # AI/ML TECH (+15 max)
        ai_keywords = ['ai', 'llm', 'gpt', 'claude', 'ml', 'machine learning', 
                       'nlp', 'openai', 'anthropic', 'transformer']
        ai_found = [kw for kw in ai_keywords if kw in job_text]
        if ai_found:
            score += min(len(ai_found) * 5, 15)
            reasons.append(f"✅ AI/ML: {', '.join(ai_found[:2])}")
        
        # STARTUP/AUTONOMY (+10 max)
        startup_kw = ['startup', 'seed', 'equity', 'yc', '0-1', 'founding', 'early stage']
        startup_found = [kw for kw in startup_kw if kw in job_text]
        if startup_found:
            score += min(len(startup_found) * 5, 10)
            reasons.append(f"✅ Stage: {', '.join(startup_found[:2])}")
        
        # REMOTE (+5)
        if job.remote_allowed or 'remote' in job_text:
            score += 5
            reasons.append("✅ Remote")
        
        # WEB3 BONUS (+5)
        web3_kw = ['web3', 'blockchain', 'crypto', 'defi', 'dao']
        if any(kw in job_text for kw in web3_kw):
            score += 5
            reasons.append("✅ Web3")
        
        if not reasons:
            reasons.append("📋 Passed career gate")
        
        return min(score, 100), reasons
    
    async def score_jobs(self, profile: Profile, jobs: List[JobPosting]) -> List[JobPosting]:
        """Score and sort jobs by relevance"""
        for job in jobs:
            score, reasons = self.calculate_match_score(profile, job)
            job.match_score = score
            job.match_reasons = reasons
        
        # Sort by score
        jobs.sort(key=lambda j: j.match_score, reverse=True)
        return jobs
    
    def filter_jobs(
        self,
        jobs: List[JobPosting],
        min_score: float = 50.0,
        exclude_keywords: List[str] = None
    ) -> List[JobPosting]:
        """Filter jobs by criteria"""
        filtered = []
        
        exclude_keywords = exclude_keywords or self.settings.excluded_keywords
        exclude_lower = [k.lower() for k in exclude_keywords]
        
        for job in jobs:
            # Check minimum score
            if job.match_score < min_score:
                continue
            
            # Check excluded keywords
            job_text_lower = (job.title + " " + job.description).lower()
            if any(kw in job_text_lower for kw in exclude_lower):
                continue
            
            filtered.append(job)
        
        return filtered