"""A reply Elena is waiting for (10 Dec 2026: Anthropic support, Explore creator invitation) always reaches Telegram.

She asked "all my folders inside zoho and gmail 24/7 monitored for such kinds of replies". The watcher already reads
every incoming folder hourly; the gap was the judgement: the job classifier would call support mail "not a job reply".
These pin the fixed rule, and that a recruiter named Claude stays on the job path.
"""
from src.autonomous.response_detector import watched_reply_verdict

SUPPORT = "support@" "anthropic.com"


def test_reply_naming_the_conversation_id_alerts_from_any_sender():
    v = watched_reply_verdict("no-reply@" "intercom-mail.com", "Help desk", "New reply",
                              "Re: conversation 215477242274824\nHi Elena, about Explore creators...")
    assert v["alert"] is True and "215477242274824" in v["why"]


def test_anthropic_support_reply_alerts():
    v = watched_reply_verdict(SUPPORT, "Anthropic Support", "Re: your question about Explore", "Hi Elena, thanks for writing.")
    assert v["alert"] is True


def test_help_desk_with_anthropic_display_name_alerts():
    v = watched_reply_verdict("agent@" "helpdesk-vendor.io", "Anthropic Support", "We replied to your conversation", "...")
    assert v["alert"] is True


def test_anthropic_product_news_is_silent():
    v = watched_reply_verdict("news@" "claude.com", "Claude", "Introducing faster models", "New this month: speed.")
    assert v["alert"] is False


def test_recruiter_called_claude_stays_on_the_job_path():
    assert watched_reply_verdict("claude.dupont@" "acme-talent.com", "Claude Dupont",
                                 "Re: your application - reply needed", "Can we talk Tuesday?") is None


def test_unrelated_mail_is_not_watched():
    assert watched_reply_verdict("jane@" "acme-talent.com", "Jane", "Interview next week?", "Are you free?") is None


def test_receipts_and_model_notices_are_silent_even_with_support_in_the_footer():
    footer = "\n\nQuestions? Contact support. Please do not reply to this email."
    for subj in ("Your receipt from Anthropic, PBC #2624-5569-0975",
                 "[Action required]: Deprecation reminder for Claude Sonnet 4.5",
                 "We're retiring Dispatch, starting December 7", "Introducing Claude Fable 5.2"):
        assert watched_reply_verdict("invoice@" "mail.anthropic.com", "Anthropic", subj, "Details." + footer)["alert"] is False
