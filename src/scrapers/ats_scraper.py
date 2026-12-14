"""
🔥 ATS API SCRAPER - THE FIX THAT ACTUALLY WORKS!

Unlike web scrapers that get blocked, these are PUBLIC APIs that 
ATS companies WANT you to use. No auth needed!

Supported:
- Greenhouse (200+ YC companies: Anthropic, OpenAI, Vercel, etc.)
- Lever (150+ companies: HuggingFace, Cohere, etc.)
- Workable (100+ companies)

Author: VibeJobHunter Phase 1 Upgrade
Date: December 2025
"""

import asyncio
import aiohttp
import logging
from datetime import datetime
from typing import List, Dict, Optional, Any
from pathlib import Path
import json

logger = logging.getLogger(__name__)

# 🔧 UPGRADE 1: Hard observability - machine-auditable logs
RUN_ID = datetime.utcnow().strftime("%Y%m%d-%H%M%S")

# =====================================
# CURATED TARGET COMPANIES - AI/STARTUP FOCUS
# =====================================

GREENHOUSE_COMPANIES = [
    # ═══════════════════════════════════════════════════════════════
    # 🌎 LATAM-NEARSHORE + REMOTE-FIRST (added 2026-07-30) — PRIORITY 0
    #
    # WHY THESE COME FIRST: _fetch_from_all_sources slices every list with
    # [:max_companies] (job_monitor passes 40). Appending at the end would put
    # them outside the slice and they'd never be fetched — the same crowding bug
    # that starved the region-tagged sources in June. Nothing below is removed.
    #
    # Every slug below was VERIFIED LIVE 2026-07-30 against
    # boards-api.greenhouse.io and returned real open jobs (count at probe time).
    # These firms hire remote / LATAM by design and pay in Elena's $3K+ band.
    # ═══════════════════════════════════════════════════════════════
    # 2026-12-13: boards the Google Jobs door had already learned (src/search/origin_boards.json) but
    # this reader never opened; same 13 Dec check as the Ashby list below.
    "nortal",           # 26 jobs — AI solution architects, LATAM
    "robotsandpencils", # 22 jobs — AI product, remote LATAM
    "remotecom",      # Remote.com — 212 jobs, global-remote employer of record
    "gitlab",         # 183 jobs, all-remote company
    "wizeline",       # 33 jobs, LATAM nearshore (Mexico)
    "turing",         # 28 jobs, remote talent marketplace
    "arionkoder",     # 19 jobs, LATAM nearshore (Argentina)
    "make",           # 17 jobs, Make.com — THE automation platform, Elena's lane
    "moduscreate",    # 11 jobs, nearshore/remote
    "teravision",     # 4 jobs, LATAM nearshore (Venezuela/Colombia)

    # 🎬 a16z Top 100 Consumer AI — added 5 Oct 2026 (Elena's go)
    "heygen",         # 22 jobs — AI avatar video; creative-AI lane

    # ═══════════════════════════════════════════════════════════════
    # 🎯 TOP AI COMPANIES - January 2026 (PRIORITY 1)
    # ═══════════════════════════════════════════════════════════════

    # Frontier AI Labs (HIGHEST PRIORITY)
    "anthropic",      # Claude - TOP PRIORITY! ~300 jobs
    "xai",            # Elon Musk's AI company
    
    # 🆕 HOT AI STARTUPS - Recently Funded (2024-2025)
    "imbue",          # AI reasoning (formerly Generally Intelligent)
    
    # AI Infrastructure & MLOps
    "databricks",     # Data + AI platform ~700 jobs
    "labelbox",       # Data labeling for ML
    "baseten",        # ML deployment
    "pinecone",       # Vector database
    "weaviate",       # Vector database
    "qdrant",         # Vector database
    "chroma",         # Vector database
    "marqo",          # Vector search
    
    # AI Products & Applications
    "perplexity",     # AI search
    "runway",         # AI video generation
    "midjourney",     # AI image generation
    "character",      # Character.AI
    "jasper",         # AI writing
    "grammarly",      # AI writing assistant
    "copy-ai",        # AI copywriting
    "stability-ai",   # Stable Diffusion
    "inflection",     # Personal AI (Pi)
    "adept",          # AI agents
    "cohere",         # Enterprise LLMs
    "ai21labs",       # Jurassic models
    "eleven-labs",    # AI voice generation
    "synthesia",      # AI video avatars
    "descript",       # AI audio/video editing
    "otter-ai",       # AI meeting notes
    "gong",           # AI for sales
    "chorus-ai",      # Conversation intelligence
    
    # AI in Robotics & Autonomous Systems  
    "figure",         # Figure AI - humanoid robots
    "nuro",           # Autonomous delivery
    "waymo",          # Self-driving
    "cruise",         # Self-driving
    "covariant",      # AI for robotics
    "physical-intelligence", # Robotics AI
    "1x-technologies", # Humanoid robots
    "sanctuary-ai",   # Humanoid robots
    "boston-dynamics", # Robot maker
    
    # AI Developer Tools (PRIORITY 2)
    "cursor",         # AI code editor - RELEVANT!
    "replit",         # AI coding
    "sourcegraph",    # Code intelligence
    "codeium",        # AI code completion
    "tabnine",        # AI code assistant
    "github",         # GitHub Copilot team
    "gitlab",         # GitLab Duo AI
    
    # ═══════════════════════════════════════════════════════════════
    # Dev Tools / Infrastructure
    # ═══════════════════════════════════════════════════════════════
    "stripe",         # Payments ~550 jobs
    "figma",          # Design tool ~150 jobs
    "vercel",         # Frontend cloud ~80 jobs
    "retool",         # Internal tools
    "webflow",        # No-code web
    "airtable",       # No-code database
    "notion",         # Knowledge management
    "linear",         # Project management
    "supabase",       # Backend as a service
    "neon",           # Serverless Postgres
    "planetscale",    # MySQL platform
    "convex",         # Backend platform
    
    # ═══════════════════════════════════════════════════════════════
    # Fintech with AI (Good roles)
    # ═══════════════════════════════════════════════════════════════
    "mercury",        # Banking
    "brex",           # Corporate cards
    "ramp",           # Expense management
    "plaid",          # Financial data
    
    # ═══════════════════════════════════════════════════════════════
    # Data & Analytics
    # ═══════════════════════════════════════════════════════════════
    "snowflake",      # Data cloud
    "datadog",        # Monitoring
    "dbt-labs",       # Data transformation
    "airbyte",        # Data integration
    "fivetran",       # Data pipelines
    "hex",            # Data notebooks
    "observable",     # Data visualization
    
    # ═══════════════════════════════════════════════════════════════
    # Remote-first (Good for Panama timezone)
    # ═══════════════════════════════════════════════════════════════
    "remote",         # Remote HR
    "gitlab",         # DevOps - fully remote
    "zapier",         # Automation
    "calendly",       # Scheduling
    "loom",           # Video messaging
    "miro",           # Whiteboarding
    "asana",          # Project management
    "deel",           # Global payroll
    "gusto",          # HR/Payroll
    "rippling",       # HR platform
    "sentry",         # Error tracking

    # ═══════════════════════════════════════════════════════════════
    # ⚰️ BOARD 404 on 5 Oct 2026 (Greenhouse) — moved here, NOT removed. They sat inside the
    # [:max_companies=40] slice and wasted fetch slots. Re-probe before moving back up.
    # ═══════════════════════════════════════════════════════════════
    "openai",         # GPT/ChatGPT
    "deepmind",       # Google DeepMind
    "meta",           # Meta AI (LLaMA)
    "google",         # Google AI (Gemini)
    "microsoft",      # Microsoft AI (Copilot)
    "cognition-labs", # Devin AI - autonomous coding
    "magic-ai",       # AI coding - $320M raised
    "poolside",       # AI coding assistant
    "factory-ai",     # AI coding (Dragonfly)
    "augment",        # AI coding (ex-Google)
    "harvey-ai",      # AI for lawyers - $80M
    "glean",          # AI enterprise search - $200M
    "sierra-ai",      # AI customer service (Bret Taylor)
    "writer",         # Enterprise AI writing
    "groq",           # AI inference chips - FAST!
    "contextual-ai",  # RAG company (Douwe Kiela)
    "langchain",      # AI dev framework - LangSmith
    "poe",            # AI chat (Quora)
    "scale",          # Scale AI - data labeling
    "weights-biases", # ML experiment tracking
    "roboflow",       # Computer vision platform
    "huggingface",    # ML model hub
    "replicate",      # ML model deployment
    "modal",          # Cloud for AI/ML
    "anyscale",       # Ray - distributed ML
    "together-ai",    # Open source AI
    "fireworks-ai",   # AI inference
]

LEVER_COMPANIES = [
    # ═══════════════════════════════════════════════════════════════
    # 🌎 REMOTE-FIRST (added 2026-07-30) — PRIORITY 0, verified live on api.lever.co
    # ═══════════════════════════════════════════════════════════════
    "toptal",         # 22 jobs — remote talent marketplace, LATAM-friendly

    # ═══════════════════════════════════════════════════════════════
    # AI/ML Companies on Lever (January 2026)
    # ═══════════════════════════════════════════════════════════════
    "huggingface",    # ML model hub - PRIORITY!
    "cohere",         # Enterprise LLMs
    "mistral",        # Open source LLMs - PRIORITY!
    "stability",      # Stable Diffusion
    "together",       # Together AI
    "lightning-ai",   # PyTorch Lightning
    "weights-and-biases",
    "nomic-ai",       # Open source embeddings
    "llamaindex",     # RAG framework
    "voyageai",       # Embeddings
    "unstructured",   # Document processing for AI
    
    # Data/Infrastructure
    "databricks",
    "mongodb",
    "redis",
    "elastic",
    "confluent",
    "clickhouse",
    "timescale",
    "cockroachlabs",
    "singlestore",    # Real-time database
    "motherduck",     # DuckDB cloud
    "tinybird",       # Real-time analytics
    
    # Developer Tools
    "postman",
    "hashicorp",
    "pulumi",
    "gitpod",
    "codespaces",     # Cloud dev environments
    "buildkite",      # CI/CD
    "circleci",       # CI/CD
    "launchdarkly",   # Feature flags
    "split",          # Feature flags
    
    # 🆕 AI-Forward Tech Companies
    "plaid",          # Financial data + AI
    "twilio",         # Communications + AI
    "segment",        # Customer data + AI
    "amplitude",      # Analytics + AI
    "mixpanel",       # Analytics + AI
]

WORKABLE_COMPANIES = [
    # ═══════════════════════════════════════════════════════════════
    # AI Startups on Workable (January 2026)
    # ═══════════════════════════════════════════════════════════════
    "stability-ai",
    "relevance-ai",
    "dust-ai",
    "fixie-ai",
    "baseten",
    "predibase",
    "descript",
    "assembly-ai",
    "deepgram",
    "rev-ai",         # Speech-to-text
    "speechmatics",   # Speech AI
    "lilt",           # AI translation
    "unbabel",        # AI translation
    "krisp",          # AI noise cancellation
    "sanas",          # AI accent translation
    "moveworks",      # IT support AI
    "forethought",    # AI customer service
]

# =====================================
# ASHBY COMPANIES - YC FAVORITES (EXPANDED!)
# =====================================
# Ashby is used by many YC companies for modern hiring
# API: https://jobs.ashbyhq.com/{company}/api/jobs
ASHBY_COMPANIES = [
    # ═══════════════════════════════════════════════════════════════
    # 🌎 LATAM-NEARSHORE + REMOTE-FIRST (added 2026-07-30) — PRIORITY 0
    # Prepended for the same [:max_companies] slicing reason as Greenhouse.
    # All VERIFIED LIVE 2026-07-30 against api.ashbyhq.com/posting-api/job-board.
    # ═══════════════════════════════════════════════════════════════
    # 2026-10-29: Scale Army's board. The slug really has spaces (Ashby accepts it
    # URL-encoded: /posting-api/job-board/Scale%20Army%20Careers → 200, 77 jobs).
    # VJH had met 14 Scale Army roles through Google Jobs since Aug 5 — every one an
    # automation-engineer title — and never once their "AI Native Senior SEO & GEO
    # Operator" (published 1 Sep) or "SEO & GEO Specialist", Elena's own lane; she
    # found the first by hand on the careers page. Google Jobs only shows what the
    # search terms ask for; the board shows everything they have open.
    # 2026-12-13: boards the Google Jobs door had already learned (src/search/origin_boards.json) but
    # this full-board reader never opened. All 181 such boards were run through the gates and the
    # judge on 13 Dec; these are the ones with a fitting, LATAM-open role. Same miss as Scale Army.
    "empirical",      # 8 jobs — fractional AI strategy / CTO, LATAM
    "whippy",         # 25 jobs — AI agents; remote LATAM or US
    "pencil",         # 23 jobs — generative-AI creative; LATAM roles
    "wagmo",          # 9 jobs — AI automation, remote
    "Scale Army Careers",  # 77 jobs — nearshore recruiter, every posting "open to LATAM"
    "truelogic",      # 182 jobs — LATAM nearshore, AND THEY ALREADY REPLIED TO ELENA
    "n8n",            # 40 jobs — workflow-automation platform, exactly Elena's lane
    "oyster",         # 21 jobs — global-remote employer of record
    "andela",         # 19 jobs — global remote talent network (strong LATAM presence)
    "zapier",         # 14 jobs — automation platform, fully remote worldwide
    "modus",          # 12 jobs — Modus Create, nearshore/remote
    "relevanceai",    # 9 jobs — AI agent platform
    "close",          # 7 jobs — Close CRM, fully remote
    "buffer",         # 2 jobs — fully remote, and Elena already uses their API

    # ═══════════════════════════════════════════════════════════════
    # 🎬 a16z Top 100 Consumer AI (Oct 2026) — added 5 Oct 2026, Elena's go.
    # Boards probed live 5 Oct; remote lane roles seen (creative-AI / growth / ops).
    # docs: cto-aipa docs/job-search/2026-10-05_A16Z_TOP100_VJH_FIT.md
    # ═══════════════════════════════════════════════════════════════
    "zeely",          # 25 jobs — AI video ads; Remote PM viral video ads, growth/business ops
    "suno",           # 66 jobs — AI music; remote creative contracts
    "krea",           # 12 jobs — AI image/video; Creative Lead SF or Remote
    "openart",        # 28 jobs — AI art; creator/community roles
    "lovable",        # 78 jobs — AI app builder; product experience / content
    "gamma",          # 25 jobs — AI presentations
    "genspark",       # 8 jobs — AI agents; solutions engineer

    # ═══════════════════════════════════════════════════════════════
    # AI/ML Companies (HIGHEST PRIORITY)
    # ═══════════════════════════════════════════════════════════════
    "cohere",         # Enterprise LLMs
    "cerebras",       # AI chips/hardware
    "anyscale",       # Ray distributed ML
    "modal",          # AI cloud
    "perplexity",     # AI search
    "dust",           # AI assistants
    
    # ═══════════════════════════════════════════════════════════════
    # YC-backed Startups (Good AI roles)
    # ═══════════════════════════════════════════════════════════════
    "ramp",           # Fintech with AI
    "deel",           # Global payroll
    "vanta",          # Security compliance
    "mercury",        # Banking
    "snyk",           # Developer security
    
    # ═══════════════════════════════════════════════════════════════
    # Dev Tools (Good engineering roles)
    # ═══════════════════════════════════════════════════════════════
    "linear",         # Project management
    "raycast",        # Productivity app
    "posthog",        # Product analytics
    "airplane",       # Internal tools
    "dagster",        # Data orchestration
    "dbt-labs",       # Data transformation
    "hex",            # Data notebooks
    "deepnote",       # Data notebooks
    "prefect",        # Data orchestration
    "temporal",       # Workflow orchestration
    "inngest",        # Event-driven functions
    "trigger-dev",    # Background jobs
    "knock",          # Notifications API
    "courier",        # Notifications
    "resend",         # Email API (YOUR EMAIL PROVIDER!)
    
    # ═══════════════════════════════════════════════════════════════
    # Infrastructure
    # ═══════════════════════════════════════════════════════════════
    "retool",         # Internal tools
    "zip",            # Procurement
    "ashby",          # ATS (meta!)
    "vercel",         # Frontend cloud
    "neon",           # Serverless Postgres
    "supabase",       # Backend as a service
    "convex",         # Backend platform
    "planetscale",    # MySQL platform
    "railway",        # Cloud deployment (YOUR DEPLOYMENT!)
    "render",         # Cloud platform
    "fly",            # Edge compute
    "upstash",        # Serverless Redis/Kafka
    "val-town",       # Cloud functions
    "deno",           # JS runtime

    # ═══════════════════════════════════════════════════════════════
    # ⚰️ BOARD 404 on 5 Oct 2026 (Ashby) — moved here, NOT removed. They sat inside the
    # [:max_companies=40] slice and wasted fetch slots. Re-probe before moving back up.
    # ═══════════════════════════════════════════════════════════════
    "adept",          # AI agents
    "inflection",     # Pi AI
    "together-ai",    # Open source AI
    "replicate",      # ML deployment
    "character-ai",   # Character AI
    "notion-ai",      # Notion AI features
    "mem-ai",         # AI notes
    "clay",           # AI data enrichment
    "bardeen",        # AI automation
    "browse-ai",      # AI web scraping
    "spell",          # AI writing
    "brex",           # Corporate cards
    "gusto",          # HR/Payroll
    "scale-ai",       # Data labeling
    "lattice",        # HR platform
    "gem",            # Recruiting
    "rippling",       # HR platform
    "tines",          # Security automation
    "contrast",       # App security
]

# =====================================
# RECRUITEE COMPANIES (EU startups favorite)
# =====================================
RECRUITEE_COMPANIES = [
    # AI/ML Companies
    "deepl",          # AI translation - great match!
    "photoroom",      # AI photo editing
    "dataiku",        # Data science platform
    "algolia",        # AI search
    "contentful",     # Headless CMS
    "miro",           # Collaboration
    "personio",       # HR platform
    "n8n",            # Workflow automation
    "strapi",         # Headless CMS
    "snyk",           # Security
]

# =====================================
# BREEZY HR COMPANIES
# =====================================
BREEZYHR_COMPANIES = [
    # Startups using Breezy
    "buffer",         # Social media
    "doordash",       # Delivery
    "chili-piper",    # Sales automation
    "gorgias",        # Customer support AI
    "front",          # Team inbox
    "lattice",        # HR platform
    "apollo",         # Sales intelligence
    "lemlist",        # Email outreach
]

# =====================================
# SMARTRECRUITERS COMPANIES (Enterprise)
# =====================================
SMARTRECRUITERS_COMPANIES = [
    # AI/Tech companies
    "visa",           # Fintech
    "bosch",          # IoT/AI
    "sap",            # Enterprise
    "siemens",        # Industrial AI
    "linkedin",       # Social/AI
    "spotify",        # Music AI
    "booking",        # Travel AI
    "zalando",        # E-commerce AI
]


class JobPosting:
    """Simple JobPosting class for compatibility"""
    def __init__(
        self,
        id: str,
        title: str,
        company: str,
        location: str,
        description: str,
        url: str,
        source: str = "ats",
        posted_date: Optional[datetime] = None,
        remote_allowed: bool = False,
        job_type: str = "",
        requirements: Optional[List[str]] = None,
        responsibilities: Optional[List[str]] = None,
        match_score: float = 0.0,
        trace_id: str = "",  # 🔧 UPGRADE 5: Telegram-ready trace ID
        **kwargs
    ):
        self.id = id
        self.title = title
        self.company = company
        self.location = location
        self.description = description
        self.url = url
        self.source = source
        self.posted_date = posted_date or datetime.now()
        self.remote_allowed = remote_allowed
        self.job_type = job_type
        self.requirements = requirements or []
        self.responsibilities = responsibilities or []
        self.match_score = match_score
        self.trace_id = trace_id  # 🔧 UPGRADE 5: Audit-grade tracking
        
        # Store any additional fields
        for key, value in kwargs.items():
            setattr(self, key, value)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary"""
        return {
            'id': self.id,
            'title': self.title,
            'company': self.company,
            'location': self.location,
            'description': self.description,
            'url': self.url,
            'source': self.source,
            'posted_date': self.posted_date.isoformat() if self.posted_date else None,
            'remote_allowed': self.remote_allowed,
            'job_type': self.job_type,
            'requirements': self.requirements,
            'responsibilities': self.responsibilities,
            'match_score': self.match_score,
            'trace_id': self.trace_id
        }
    
    def model_dump(self) -> Dict[str, Any]:
        """Pydantic compatibility"""
        return self.to_dict()


class ATSScraper:
    """
    Scrape jobs from ATS (Applicant Tracking System) APIs.
    
    These are PUBLIC APIs - no authentication needed!
    Much more reliable than web scraping.
    """
    
    def __init__(self):
        self.session: Optional[aiohttp.ClientSession] = None
        self.cache_dir = Path("autonomous_data/ats_cache")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        
        # Statistics - 🔧 UPGRADE 3: Company-level counters
        self.stats = {
            "greenhouse_jobs": 0,
            "lever_jobs": 0,
            "workable_jobs": 0,
            "ashby_jobs": 0,
            "recruitee_jobs": 0,
            "breezyhr_jobs": 0,
            "smartrecruiters_jobs": 0,
            "total_companies_checked": 0,
            "greenhouse_companies_with_jobs": 0,
            "lever_companies_with_jobs": 0,
            "workable_companies_with_jobs": 0,
            "ashby_companies_with_jobs": 0,
            "recruitee_companies_with_jobs": 0,
            "breezyhr_companies_with_jobs": 0,
            "smartrecruiters_companies_with_jobs": 0,
            "errors": []
        }
        
        logger.info(f"[RUN {RUN_ID}][ATS][INIT] Scraper initialized with working APIs")
        logger.info(f"[RUN {RUN_ID}][ATS][CONFIG] Targeting {len(GREENHOUSE_COMPANIES)} Greenhouse + {len(LEVER_COMPANIES)} Lever + {len(WORKABLE_COMPANIES)} Workable + {len(ASHBY_COMPANIES)} Ashby companies")
    
    async def __aenter__(self):
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=30),
            headers={"User-Agent": "VibeJobHunter/1.0 (Job Search Bot)"}
        )
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()
    
    # =====================================
    # GREENHOUSE API (Most YC companies use this!)
    # =====================================
    
    async def fetch_greenhouse_jobs(self, company_slug: str) -> List[Dict[str, Any]]:
        """
        Fetch jobs from Greenhouse API.
        
        API Docs: https://developers.greenhouse.io/job-board.html
        
        Example companies: anthropic, openai, vercel, linear, replicate
        """
        url = f"https://boards-api.greenhouse.io/v1/boards/{company_slug}/jobs"
        
        try:
            if not self.session:
                async with aiohttp.ClientSession() as temp_session:
                    async with temp_session.get(url) as response:
                        if response.status == 200:
                            data = await response.json()
                            return data.get("jobs", [])
                        elif response.status == 404:
                            logger.debug(f"[RUN {RUN_ID}][GREENHOUSE][{company_slug}] Not found (404)")
                            return []
                        else:
                            logger.warning(f"[RUN {RUN_ID}][GREENHOUSE][{company_slug}] Status {response.status}")
                            return []
            else:
                async with self.session.get(url) as response:
                    if response.status == 200:
                        data = await response.json()
                        jobs = data.get("jobs", [])
                        if jobs:
                            logger.info(f"[RUN {RUN_ID}][GREENHOUSE][{company_slug}] Found {len(jobs)} jobs")
                        return jobs
                    elif response.status == 404:
                        logger.debug(f"[RUN {RUN_ID}][GREENHOUSE][{company_slug}] Not found (404)")
                        return []
                    else:
                        logger.debug(f"[RUN {RUN_ID}][GREENHOUSE][{company_slug}] Status {response.status}")
                        return []
        except asyncio.TimeoutError:
            logger.warning(f"[RUN {RUN_ID}][GREENHOUSE][{company_slug}] Timeout")
            return []
        except Exception as e:
            logger.error(f"[RUN {RUN_ID}][GREENHOUSE][{company_slug}] Error: {e}")
            self.stats["errors"].append(f"greenhouse:{company_slug}:{str(e)}")
            return []
    
    def _parse_greenhouse_job(self, job_data: Dict, company_slug: str) -> JobPosting:
        """Convert Greenhouse API response to JobPosting"""
        location = job_data.get("location", {})
        location_name = location.get("name", "Remote") if isinstance(location, dict) else str(location)
        
        # Extract department if available
        departments = job_data.get("departments", [])
        department = departments[0].get("name", "") if departments else ""
        
        # Parse date safely
        posted_date = datetime.now()
        try:
            date_str = job_data.get("updated_at", "")
            if date_str:
                # Handle ISO format with Z
                date_str = date_str.replace("Z", "+00:00")
                posted_date = datetime.fromisoformat(date_str)
        except Exception:
            pass
        
        job_id = job_data.get('id', '')
        trace_id = f"{company_slug}:{job_id}"  # 🔧 UPGRADE 5: Audit-grade trace ID
        
        return JobPosting(
            id=f"gh_{company_slug}_{job_id}",
            title=job_data.get("title", ""),
            company=company_slug.replace("-", " ").title(),
            location=location_name,
            description=job_data.get("content", "")[:2000],  # API returns full content
            requirements=[],  # Will be extracted from description
            responsibilities=[],
            source="greenhouse",
            url=job_data.get("absolute_url", ""),
            posted_date=posted_date,
            remote_allowed="remote" in location_name.lower() or "anywhere" in location_name.lower(),
            match_score=0.0,
            trace_id=trace_id,  # 🔧 UPGRADE 5
            department=department
        )
    
    # =====================================
    # LEVER API
    # =====================================
    
    async def fetch_lever_jobs(self, company_slug: str) -> List[Dict[str, Any]]:
        """
        Fetch jobs from Lever API.
        
        API Docs: https://github.com/lever/postings-api
        
        Example companies: huggingface, cohere, stability
        """
        url = f"https://api.lever.co/v0/postings/{company_slug}"
        
        try:
            if not self.session:
                return []
            
            async with self.session.get(url) as response:
                if response.status == 200:
                    jobs = await response.json()
                    if jobs and isinstance(jobs, list):
                        logger.info(f"[RUN {RUN_ID}][LEVER][{company_slug}] Found {len(jobs)} jobs")
                    return jobs if isinstance(jobs, list) else []
                elif response.status == 404:
                    logger.debug(f"[RUN {RUN_ID}][LEVER][{company_slug}] Not found (404)")
                    return []
                else:
                    logger.debug(f"[RUN {RUN_ID}][LEVER][{company_slug}] Status {response.status}")
                    return []
        except asyncio.TimeoutError:
            logger.warning(f"[RUN {RUN_ID}][LEVER][{company_slug}] Timeout")
            return []
        except Exception as e:
            logger.error(f"[RUN {RUN_ID}][LEVER][{company_slug}] Error: {e}")
            self.stats["errors"].append(f"lever:{company_slug}:{str(e)}")
            return []
    
    def _parse_lever_job(self, job_data: Dict, company_slug: str) -> JobPosting:
        """Convert Lever API response to JobPosting"""
        categories = job_data.get("categories", {})
        location = categories.get("location", "Remote")
        commitment = categories.get("commitment", "")
        
        # Build description from lists
        description_parts = []
        for section in job_data.get("lists", []):
            description_parts.append(f"{section.get('text', '')}\n{section.get('content', '')}")
        
        # Parse date safely
        posted_date = datetime.now()
        try:
            created_at = job_data.get("createdAt", 0)
            if created_at:
                posted_date = datetime.fromtimestamp(created_at / 1000)
        except Exception:
            pass
        
        description = job_data.get("descriptionPlain", "") or "\n".join(description_parts)
        
        job_id = job_data.get('id', '')
        trace_id = f"{company_slug}:{job_id}"  # 🔧 UPGRADE 5
        
        return JobPosting(
            id=f"lever_{company_slug}_{job_id}",
            title=job_data.get("text", ""),
            company=company_slug.replace("-", " ").title(),
            location=location,
            description=description[:2000],
            requirements=[],
            responsibilities=[],
            source="lever",
            url=job_data.get("hostedUrl", ""),
            posted_date=posted_date,
            remote_allowed="remote" in location.lower(),
            job_type=commitment,
            match_score=0.0,
            trace_id=trace_id  # 🔧 UPGRADE 5
        )
    
    # =====================================
    # WORKABLE API
    # =====================================
    
    async def fetch_workable_jobs(self, company_slug: str) -> List[Dict[str, Any]]:
        """
        Fetch jobs from Workable.
        
        Note: Workable's API is less standardized, we scrape their JSON endpoint
        """
        url = f"https://apply.workable.com/api/v3/accounts/{company_slug}/jobs"
        
        try:
            if not self.session:
                return []
            
            async with self.session.get(url) as response:
                if response.status == 200:
                    data = await response.json()
                    jobs = data.get("results", [])
                    if jobs:
                        logger.info(f"[RUN {RUN_ID}][WORKABLE][{company_slug}] Found {len(jobs)} jobs")
                    return jobs
                elif response.status == 404:
                    logger.debug(f"[RUN {RUN_ID}][WORKABLE][{company_slug}] Not found (404)")
                    return []
                else:
                    logger.debug(f"[RUN {RUN_ID}][WORKABLE][{company_slug}] Status {response.status}")
                    return []
        except asyncio.TimeoutError:
            logger.warning(f"[RUN {RUN_ID}][WORKABLE][{company_slug}] Timeout")
            return []
        except Exception as e:
            logger.error(f"[RUN {RUN_ID}][WORKABLE][{company_slug}] Error: {e}")
            return []
    
    def _parse_workable_job(self, job_data: Dict, company_slug: str) -> JobPosting:
        """Convert Workable response to JobPosting"""
        location_data = job_data.get("location", {})
        location_str = location_data.get("city", "Remote") if isinstance(location_data, dict) else "Remote"
        
        job_id = job_data.get('shortcode', '')
        trace_id = f"{company_slug}:{job_id}"  # 🔧 UPGRADE 5
        
        return JobPosting(
            id=f"workable_{company_slug}_{job_id}",
            title=job_data.get("title", ""),
            company=company_slug.replace("-", " ").title(),
            location=location_str,
            description=job_data.get("description", "")[:2000],
            requirements=[],
            responsibilities=[],
            source="workable",
            url=f"https://apply.workable.com/{company_slug}/j/{job_id}",
            posted_date=datetime.now(),
            remote_allowed=job_data.get("remote", False),
            match_score=0.0,
            trace_id=trace_id  # 🔧 UPGRADE 5
        )
    
    # =====================================
    # ASHBY API (YC Companies Favorite!)
    # =====================================
    
    async def fetch_ashby_jobs(self, company_slug: str) -> List[Dict[str, Any]]:
        """
        Fetch jobs from Ashby's public job board API.
        
        Ashby has TWO possible APIs:
        1. REST: https://api.ashbyhq.com/posting-api/job-board/{company}
        2. Jobs page: https://jobs.ashbyhq.com/{company}
        """
        # Try the posting API first (more reliable)
        api_url = f"https://api.ashbyhq.com/posting-api/job-board/{company_slug}"
        
        try:
            if not self.session:
                return []
            
            # First try the REST API
            async with self.session.get(
                api_url,
                headers={
                    "Accept": "application/json",
                    "User-Agent": "VibeJobHunter/1.0"
                }
            ) as response:
                if response.status == 200:
                    data = await response.json()
                    
                    # Ashby REST API returns jobs in 'jobs' array
                    jobs_data = data.get("jobs", [])
                    
                    if jobs_data:
                        # Add company_slug to each job
                        for job in jobs_data:
                            job["company_slug"] = company_slug
                        logger.info(f"[RUN {RUN_ID}][ASHBY][{company_slug}] Found {len(jobs_data)} jobs")
                        return jobs_data
                    
                    # Try nested structure if direct jobs array is empty
                    if "departments" in data:
                        jobs = []
                        for dept in data.get("departments", []):
                            for job in dept.get("jobs", []):
                                job["company_slug"] = company_slug
                                job["department"] = dept.get("name", "")
                                jobs.append(job)
                        if jobs:
                            logger.info(f"[RUN {RUN_ID}][ASHBY][{company_slug}] Found {len(jobs)} jobs (from departments)")
                        return jobs
                    
                    return []
                    
                elif response.status == 404:
                    # Company not on Ashby - this is expected for many companies
                    return []
                else:
                    logger.debug(f"[RUN {RUN_ID}][ASHBY][{company_slug}] Status {response.status}")
                    return []
                    
        except asyncio.TimeoutError:
            logger.debug(f"[RUN {RUN_ID}][ASHBY][{company_slug}] Timeout")
            return []
        except Exception as e:
            logger.debug(f"[RUN {RUN_ID}][ASHBY][{company_slug}] Error: {e}")
            return []
    
    def _parse_ashby_job(self, job_data: Dict, company_slug: str) -> JobPosting:
        """Convert Ashby response to JobPosting"""
        # Handle different API response formats - location can be string OR dict!
        raw_location = job_data.get("location")
        
        # Determine location based on type
        if isinstance(raw_location, dict):
            location = raw_location.get("name", "Remote")
        elif isinstance(raw_location, str):
            location = raw_location
        else:
            # Fallback to other fields
            location = job_data.get("locationName") or "Remote"
        
        # Handle secondary locations
        secondary = job_data.get("secondaryLocations", [])
        if secondary:
            # 2026-10-29: the posting API writes each entry as {"location": "Argentina",
            # "address": {...}} — the key is `location`. Only `locationName`/`name` were
            # read, so every secondary location was "" and a Scale Army posting listing
            # Egypt + Argentina + Ethiopia + South Africa + Nigeria reached the gate as
            # plain "Egypt". The old keys stay as fallbacks.
            sec_names = [loc.get("location", "") or loc.get("locationName", "") or loc.get("name", "")
                         for loc in secondary[:2] if isinstance(loc, dict)]
            if any(sec_names):
                location += " / " + " / ".join(filter(None, sec_names))

        job_id = job_data.get('id', '') or job_data.get('jobId', '')
        trace_id = f"{company_slug}:{job_id}"

        # Check if remote. 2026-10-29: Ashby states it structurally (`isRemote`,
        # `workplaceType: "Remote"`) while `location` is a country name, so a fully
        # remote posting tagged "Egypt" was read as on-site. Trust the structured flag.
        remote = (
            "remote" in str(location).lower() or "anywhere" in str(location).lower()
            or job_data.get("isRemote") is True
            or str(job_data.get("workplaceType", "")).lower() == "remote"
        )
        # The gates read TEXT, never the remote_allowed flag, and the description is
        # cut at 1,500 chars below — Scale Army's "Fully Remote | 9AM - 5PM PST" sits
        # past that cut, so a remote posting tagged "Egypt" failed the gate's own
        # `remote` test. Say it where the gate looks, in the convention the other
        # sources already use ("Remote — Worldwide / LATAM").
        if remote and "remote" not in str(location).lower():
            location = f"Remote — {location}"
        
        # Build description from available fields
        description_parts = []
        if job_data.get("department") or job_data.get("team"):
            description_parts.append(f"Team: {job_data.get('department') or job_data.get('team')}")
        if job_data.get("compensationTierSummary") or job_data.get("compensation"):
            comp = job_data.get("compensationTierSummary") or job_data.get("compensation")
            description_parts.append(f"Compensation: {comp}")
        if job_data.get("descriptionPlain"):
            description_parts.append(job_data.get("descriptionPlain")[:1500])
        elif job_data.get("description"):
            description_parts.append(job_data.get("description")[:1500])
        
        description = " | ".join(description_parts) if description_parts else "See job posting for details"
        
        return JobPosting(
            id=f"ashby_{company_slug}_{job_id}",
            title=job_data.get("title", ""),
            company=company_slug.replace("-", " ").title(),
            location=str(location),
            description=description,
            requirements=[],
            responsibilities=[],
            source="ashby",
            url=job_data.get("jobUrl") or f"https://jobs.ashbyhq.com/{company_slug}/{job_id}",
            posted_date=datetime.now(),
            remote_allowed=remote,
            job_type=job_data.get("employmentType") or job_data.get("type") or "Full-time",
            match_score=0.0,
            trace_id=trace_id
        )
    
    # =====================================
    # RECRUITEE API (Popular with EU startups)
    # =====================================
    
    async def fetch_recruitee_jobs(self, company_slug: str) -> List[Dict[str, Any]]:
        """
        Fetch jobs from Recruitee API.
        API: https://{company}.recruitee.com/api/offers
        """
        api_url = f"https://{company_slug}.recruitee.com/api/offers"
        
        try:
            if not self.session:
                return []
            
            async with self.session.get(
                api_url,
                headers={"Accept": "application/json", "User-Agent": "VibeJobHunter/1.0"}
            ) as response:
                if response.status == 200:
                    data = await response.json()
                    jobs = data.get("offers", [])
                    if jobs:
                        for job in jobs:
                            job["company_slug"] = company_slug
                        logger.info(f"[RUN {RUN_ID}][RECRUITEE][{company_slug}] Found {len(jobs)} jobs")
                    return jobs
                return []
        except Exception as e:
            logger.debug(f"[RUN {RUN_ID}][RECRUITEE][{company_slug}] Error: {e}")
            return []
    
    def _parse_recruitee_job(self, job_data: Dict, company_slug: str) -> JobPosting:
        """Convert Recruitee response to JobPosting"""
        job_id = str(job_data.get('id', ''))
        location = job_data.get('location', '') or job_data.get('city', '') or 'Remote'
        
        return JobPosting(
            id=f"recruitee_{company_slug}_{job_id}",
            title=job_data.get("title", ""),
            company=company_slug.replace("-", " ").title(),
            location=location,
            description=job_data.get("description", "")[:1500],
            requirements=[],
            responsibilities=[],
            source="recruitee",
            url=job_data.get("careers_url") or f"https://{company_slug}.recruitee.com/o/{job_id}",
            posted_date=datetime.now(),
            remote_allowed="remote" in str(location).lower(),
            job_type=job_data.get("employment_type_code", "Full-time"),
            match_score=0.0,
            trace_id=f"{company_slug}:{job_id}"
        )
    
    # =====================================
    # BREEZY HR API
    # =====================================
    
    async def fetch_breezyhr_jobs(self, company_slug: str) -> List[Dict[str, Any]]:
        """
        Fetch jobs from Breezy HR API.
        API: https://{company}.breezy.hr/json
        """
        api_url = f"https://{company_slug}.breezy.hr/json"
        
        try:
            if not self.session:
                return []
            
            async with self.session.get(
                api_url,
                headers={"Accept": "application/json", "User-Agent": "VibeJobHunter/1.0"}
            ) as response:
                if response.status == 200:
                    jobs = await response.json()
                    if isinstance(jobs, list) and jobs:
                        for job in jobs:
                            job["company_slug"] = company_slug
                        logger.info(f"[RUN {RUN_ID}][BREEZYHR][{company_slug}] Found {len(jobs)} jobs")
                    return jobs if isinstance(jobs, list) else []
                return []
        except Exception as e:
            logger.debug(f"[RUN {RUN_ID}][BREEZYHR][{company_slug}] Error: {e}")
            return []
    
    def _parse_breezyhr_job(self, job_data: Dict, company_slug: str) -> JobPosting:
        """Convert Breezy HR response to JobPosting"""
        job_id = str(job_data.get('id', ''))
        location = job_data.get('location', {})
        location_str = location.get('name', '') if isinstance(location, dict) else str(location) or 'Remote'
        
        return JobPosting(
            id=f"breezyhr_{company_slug}_{job_id}",
            title=job_data.get("name", "") or job_data.get("title", ""),
            company=company_slug.replace("-", " ").title(),
            location=location_str,
            description=job_data.get("description", "")[:1500],
            requirements=[],
            responsibilities=[],
            source="breezyhr",
            url=job_data.get("url") or f"https://{company_slug}.breezy.hr/p/{job_id}",
            posted_date=datetime.now(),
            remote_allowed="remote" in location_str.lower(),
            job_type=job_data.get("type", {}).get("name", "Full-time") if isinstance(job_data.get("type"), dict) else "Full-time",
            match_score=0.0,
            trace_id=f"{company_slug}:{job_id}"
        )
    
    # =====================================
    # SMARTRECRUITERS API
    # =====================================
    
    async def fetch_smartrecruiters_jobs(self, company_slug: str) -> List[Dict[str, Any]]:
        """
        Fetch jobs from SmartRecruiters API.
        API: https://api.smartrecruiters.com/v1/companies/{company}/postings
        """
        api_url = f"https://api.smartrecruiters.com/v1/companies/{company_slug}/postings"
        
        try:
            if not self.session:
                return []
            
            async with self.session.get(
                api_url,
                headers={"Accept": "application/json", "User-Agent": "VibeJobHunter/1.0"}
            ) as response:
                if response.status == 200:
                    data = await response.json()
                    jobs = data.get("content", [])
                    if jobs:
                        for job in jobs:
                            job["company_slug"] = company_slug
                        logger.info(f"[RUN {RUN_ID}][SMARTRECRUITERS][{company_slug}] Found {len(jobs)} jobs")
                    return jobs
                return []
        except Exception as e:
            logger.debug(f"[RUN {RUN_ID}][SMARTRECRUITERS][{company_slug}] Error: {e}")
            return []
    
    def _parse_smartrecruiters_job(self, job_data: Dict, company_slug: str) -> JobPosting:
        """Convert SmartRecruiters response to JobPosting"""
        job_id = str(job_data.get('id', ''))
        location = job_data.get('location', {})
        location_str = f"{location.get('city', '')}, {location.get('country', '')}".strip(', ') or 'Remote'
        
        return JobPosting(
            id=f"smartrecruiters_{company_slug}_{job_id}",
            title=job_data.get("name", ""),
            company=job_data.get("company", {}).get("name", company_slug.replace("-", " ").title()),
            location=location_str,
            description=job_data.get("jobAd", {}).get("sections", {}).get("jobDescription", {}).get("text", "")[:1500],
            requirements=[],
            responsibilities=[],
            source="smartrecruiters",
            url=f"https://jobs.smartrecruiters.com/{company_slug}/{job_id}",
            posted_date=datetime.now(),
            remote_allowed=job_data.get("location", {}).get("remote", False),
            job_type=job_data.get("typeOfEmployment", {}).get("label", "Full-time"),
            match_score=0.0,
            trace_id=f"{company_slug}:{job_id}"
        )
    
    # =====================================
    # MAIN FETCH ALL METHOD
    # =====================================
    
    async def fetch_all_jobs(
        self,
        keywords: Optional[List[str]] = None,
        max_companies: Optional[int] = None
    ) -> List[JobPosting]:
        """
        Fetch jobs from ALL ATS sources.
        
        This is the main method to use - finds real jobs from real APIs!
        
        Args:
            keywords: Optional keywords to filter jobs (e.g., ['AI', 'founding'])
            max_companies: Limit companies to check (for faster testing)
        
        Returns:
            List of JobPosting objects ready for scoring
        """
        logger.info("=" * 60)
        logger.info(f"[RUN {RUN_ID}][ATS][START] Fetching from WORKING APIs")
        logger.info("=" * 60)
        
        all_jobs: List[JobPosting] = []
        
        # Use context manager
        if not self.session:
            async with self:
                return await self._fetch_from_all_sources(keywords, max_companies)
        else:
            return await self._fetch_from_all_sources(keywords, max_companies)
    
    async def _fetch_from_all_sources(
        self,
        keywords: Optional[List[str]],
        max_companies: Optional[int]
    ) -> List[JobPosting]:
        """Internal method to fetch from all sources"""
        all_jobs: List[JobPosting] = []
        
        # Greenhouse companies
        gh_companies = GREENHOUSE_COMPANIES[:max_companies] if max_companies else GREENHOUSE_COMPANIES
        logger.info(f"[RUN {RUN_ID}][ATS][GREENHOUSE] Checking {len(gh_companies)} companies")
        
        for company in gh_companies:
            try:
                jobs_data = await self.fetch_greenhouse_jobs(company)
                
                # 🔧 UPGRADE 3: Track companies with jobs
                if jobs_data:
                    self.stats["greenhouse_companies_with_jobs"] += 1
                
                for job in jobs_data:
                    parsed = self._parse_greenhouse_job(job, company)
                    if self._matches_keywords(parsed, keywords):
                        all_jobs.append(parsed)
                        self.stats["greenhouse_jobs"] += 1
                
                self.stats["total_companies_checked"] += 1
                
                # Be nice to API
                await asyncio.sleep(0.3)
            except Exception as e:
                logger.error(f"[RUN {RUN_ID}][GREENHOUSE][{company}] Error: {e}")
        
        # Lever companies
        lever_companies = LEVER_COMPANIES[:max_companies] if max_companies else LEVER_COMPANIES
        logger.info(f"[RUN {RUN_ID}][ATS][LEVER] Checking {len(lever_companies)} companies")
        
        for company in lever_companies:
            try:
                jobs_data = await self.fetch_lever_jobs(company)
                
                # 🔧 UPGRADE 3: Track companies with jobs
                if jobs_data:
                    self.stats["lever_companies_with_jobs"] += 1
                
                for job in jobs_data:
                    parsed = self._parse_lever_job(job, company)
                    if self._matches_keywords(parsed, keywords):
                        all_jobs.append(parsed)
                        self.stats["lever_jobs"] += 1
                
                self.stats["total_companies_checked"] += 1
                await asyncio.sleep(0.3)
            except Exception as e:
                logger.error(f"[RUN {RUN_ID}][LEVER][{company}] Error: {e}")
        
        # Workable companies
        workable_companies = WORKABLE_COMPANIES[:max_companies] if max_companies else WORKABLE_COMPANIES
        logger.info(f"[RUN {RUN_ID}][ATS][WORKABLE] Checking {len(workable_companies)} companies")
        
        for company in workable_companies:
            try:
                jobs_data = await self.fetch_workable_jobs(company)
                
                # 🔧 UPGRADE 3: Track companies with jobs
                if jobs_data:
                    self.stats["workable_companies_with_jobs"] += 1
                
                for job in jobs_data:
                    parsed = self._parse_workable_job(job, company)
                    if self._matches_keywords(parsed, keywords):
                        all_jobs.append(parsed)
                        self.stats["workable_jobs"] += 1
                
                self.stats["total_companies_checked"] += 1
                await asyncio.sleep(0.3)
            except Exception as e:
                logger.error(f"[RUN {RUN_ID}][WORKABLE][{company}] Error: {e}")
        
        # Ashby companies (YC favorites)
        ashby_companies = ASHBY_COMPANIES[:max_companies] if max_companies else ASHBY_COMPANIES
        logger.info(f"[RUN {RUN_ID}][ATS][ASHBY] Checking {len(ashby_companies)} companies")
        
        for company in ashby_companies:
            try:
                jobs_data = await self.fetch_ashby_jobs(company)
                
                if jobs_data:
                    self.stats["ashby_companies_with_jobs"] += 1
                
                for job in jobs_data:
                    parsed = self._parse_ashby_job(job, company)
                    if self._matches_keywords(parsed, keywords):
                        all_jobs.append(parsed)
                        self.stats["ashby_jobs"] += 1
                
                self.stats["total_companies_checked"] += 1
                await asyncio.sleep(0.3)
            except Exception as e:
                logger.error(f"[RUN {RUN_ID}][ASHBY][{company}] Error: {e}")
        
        # Recruitee companies (EU startups)
        recruitee_companies = RECRUITEE_COMPANIES[:max_companies] if max_companies else RECRUITEE_COMPANIES
        logger.info(f"[RUN {RUN_ID}][ATS][RECRUITEE] Checking {len(recruitee_companies)} companies")
        
        for company in recruitee_companies:
            try:
                jobs_data = await self.fetch_recruitee_jobs(company)
                
                if jobs_data:
                    self.stats["recruitee_companies_with_jobs"] += 1
                
                for job in jobs_data:
                    parsed = self._parse_recruitee_job(job, company)
                    if self._matches_keywords(parsed, keywords):
                        all_jobs.append(parsed)
                        self.stats["recruitee_jobs"] += 1
                
                self.stats["total_companies_checked"] += 1
                await asyncio.sleep(0.3)
            except Exception as e:
                logger.debug(f"[RUN {RUN_ID}][RECRUITEE][{company}] Error: {e}")
        
        # Breezy HR companies
        breezyhr_companies = BREEZYHR_COMPANIES[:max_companies] if max_companies else BREEZYHR_COMPANIES
        logger.info(f"[RUN {RUN_ID}][ATS][BREEZYHR] Checking {len(breezyhr_companies)} companies")
        
        for company in breezyhr_companies:
            try:
                jobs_data = await self.fetch_breezyhr_jobs(company)
                
                if jobs_data:
                    self.stats["breezyhr_companies_with_jobs"] += 1
                
                for job in jobs_data:
                    parsed = self._parse_breezyhr_job(job, company)
                    if self._matches_keywords(parsed, keywords):
                        all_jobs.append(parsed)
                        self.stats["breezyhr_jobs"] += 1
                
                self.stats["total_companies_checked"] += 1
                await asyncio.sleep(0.3)
            except Exception as e:
                logger.debug(f"[RUN {RUN_ID}][BREEZYHR][{company}] Error: {e}")
        
        # SmartRecruiters companies (Enterprise)
        sr_companies = SMARTRECRUITERS_COMPANIES[:max_companies] if max_companies else SMARTRECRUITERS_COMPANIES
        logger.info(f"[RUN {RUN_ID}][ATS][SMARTRECRUITERS] Checking {len(sr_companies)} companies")
        
        for company in sr_companies:
            try:
                jobs_data = await self.fetch_smartrecruiters_jobs(company)
                
                if jobs_data:
                    self.stats["smartrecruiters_companies_with_jobs"] += 1
                
                for job in jobs_data:
                    parsed = self._parse_smartrecruiters_job(job, company)
                    if self._matches_keywords(parsed, keywords):
                        all_jobs.append(parsed)
                        self.stats["smartrecruiters_jobs"] += 1
                
                self.stats["total_companies_checked"] += 1
                await asyncio.sleep(0.3)
            except Exception as e:
                logger.debug(f"[RUN {RUN_ID}][SMARTRECRUITERS][{company}] Error: {e}")
        
        # 🔧 UPGRADE 2: Fail loudly if zero jobs
        if len(all_jobs) == 0:
            logger.error(f"[RUN {RUN_ID}][ATS][CRITICAL] ZERO JOBS FOUND — PIPELINE FAILURE")
            logger.error(f"[RUN {RUN_ID}][ATS][DEBUG] Companies checked: {self.stats['total_companies_checked']}")
            logger.error(f"[RUN {RUN_ID}][ATS][DEBUG] Companies with jobs: GH={self.stats['greenhouse_companies_with_jobs']}, Lever={self.stats['lever_companies_with_jobs']}, Workable={self.stats['workable_companies_with_jobs']}, Ashby={self.stats['ashby_companies_with_jobs']}")
            logger.error(f"[RUN {RUN_ID}][ATS][DEBUG] Keywords: {keywords}")
        
        # Summary - Machine-auditable logs for 7 ATS platforms
        logger.info("=" * 60)
        logger.info(f"[RUN {RUN_ID}][ATS][COMPLETE] Scraping finished - 7 PLATFORMS!")
        logger.info(f"[RUN {RUN_ID}][ATS][GREENHOUSE] jobs={self.stats['greenhouse_jobs']} companies_with_jobs={self.stats['greenhouse_companies_with_jobs']}/{len(gh_companies)}")
        logger.info(f"[RUN {RUN_ID}][ATS][LEVER] jobs={self.stats['lever_jobs']} companies_with_jobs={self.stats['lever_companies_with_jobs']}/{len(lever_companies)}")
        logger.info(f"[RUN {RUN_ID}][ATS][WORKABLE] jobs={self.stats['workable_jobs']} companies_with_jobs={self.stats['workable_companies_with_jobs']}/{len(workable_companies)}")
        logger.info(f"[RUN {RUN_ID}][ATS][ASHBY] jobs={self.stats['ashby_jobs']} companies_with_jobs={self.stats['ashby_companies_with_jobs']}/{len(ashby_companies)}")
        logger.info(f"[RUN {RUN_ID}][ATS][RECRUITEE] jobs={self.stats['recruitee_jobs']} companies_with_jobs={self.stats['recruitee_companies_with_jobs']}/{len(recruitee_companies)}")
        logger.info(f"[RUN {RUN_ID}][ATS][BREEZYHR] jobs={self.stats['breezyhr_jobs']} companies_with_jobs={self.stats['breezyhr_companies_with_jobs']}/{len(breezyhr_companies)}")
        logger.info(f"[RUN {RUN_ID}][ATS][SMARTRECRUITERS] jobs={self.stats['smartrecruiters_jobs']} companies_with_jobs={self.stats['smartrecruiters_companies_with_jobs']}/{len(sr_companies)}")
        logger.info(f"[RUN {RUN_ID}][ATS][TOTAL] jobs={len(all_jobs)} companies_checked={self.stats['total_companies_checked']}")
        logger.info(f"[RUN {RUN_ID}][ATS][ERRORS] count={len(self.stats['errors'])}")
        logger.info("=" * 60)
        
        # Cache results
        self._cache_results(all_jobs)
        
        return all_jobs
    
    def _matches_keywords(
        self,
        job: JobPosting,
        keywords: Optional[List[str]] = None
    ) -> bool:
        """
        Check if job matches target keywords
        🔧 UPGRADE 4: Keyword filter safety with match counting
        """
        if not keywords:
            return True
        
        text = f"{job.title} {job.description}".lower()
        
        # 🔧 UPGRADE 4: Count matches instead of just any()
        matches = sum(1 for kw in keywords if kw.lower() in text)
        return matches >= 1
    
    def _cache_results(self, jobs: List[JobPosting]):
        """Cache results for debugging and resume"""
        try:
            cache_file = self.cache_dir / f"jobs_{RUN_ID}.json"
            data = [job.to_dict() for job in jobs]
            
            with open(cache_file, 'w') as f:
                json.dump(data, f, indent=2, default=str)
            
            logger.info(f"[RUN {RUN_ID}][ATS][CACHE] Saved {len(jobs)} jobs to {cache_file}")
        except Exception as e:
            logger.error(f"[RUN {RUN_ID}][ATS][CACHE] Failed to cache: {e}")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get scraping statistics"""
        return self.stats.copy()


# =====================================
# STANDALONE TEST
# =====================================

async def test_ats_scraper():
    """Test the ATS scraper - run this to verify it works!"""
    print("\n" + "="*60)
    print(f"🧪 TESTING ATS SCRAPER [RUN {RUN_ID}]")
    print("="*60 + "\n")
    
    scraper = ATSScraper()
    
    # Test with AI/engineering keywords
    jobs = await scraper.fetch_all_jobs(
        keywords=["engineer", "ai", "ml", "founding", "python", "machine learning"],
        max_companies=10  # Limit for faster testing
    )
    
    print(f"\n✅ Found {len(jobs)} relevant jobs!\n")
    
    # Show top 10
    for i, job in enumerate(jobs[:10], 1):
        print(f"{i}. {job.company} - {job.title}")
        print(f"   📍 {job.location}")
        print(f"   🔗 {job.url}")
        print(f"   🔍 Trace: {job.trace_id}")
        print()
    
    # Show stats
    stats = scraper.get_stats()
    print("\n📊 Statistics:")
    print(f"   Greenhouse jobs: {stats['greenhouse_jobs']} (from {stats['greenhouse_companies_with_jobs']} companies)")
    print(f"   Lever jobs: {stats['lever_jobs']} (from {stats['lever_companies_with_jobs']} companies)")
    print(f"   Workable jobs: {stats['workable_jobs']} (from {stats['workable_companies_with_jobs']} companies)")
    print(f"   Total companies checked: {stats['total_companies_checked']}")
    print(f"   Errors: {len(stats['errors'])}")
    
    if stats['errors']:
        print("\n⚠️  Errors encountered:")
        for error in stats['errors'][:5]:
            print(f"   - {error}")
    
    return jobs


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    asyncio.run(test_ats_scraper())