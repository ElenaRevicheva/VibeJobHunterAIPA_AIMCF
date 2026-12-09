"""Data-buyer mail alerts only when it is about AI products or her own listing.

9 Dec 2026 (Elena): DataVendor's buyer roundups landed in Zoho "Newsletter" and Gmail "Updates", and the job
classifier dropped every one (0 log lines since 1 Dec). Alerting on ALL of it would flood Telegram: most data
buyers want manually written code or enterprise records, which she does not sell. These pin the fixed rule, and
that the newly read Zoho folders never share a dedupe key.
"""
from src.autonomous.response_detector import (
    MAILBOX_FOLDERS, ResponseDetector, _is_business_development_thread, data_buyer_verdict,
)

DV = "team@" "datavendor.ai"


def test_not_a_data_buyer_platform_is_left_to_the_classifier():
    assert data_buyer_verdict("jane@" "acme-talent.com", "Interview next week?", "Are you free Tuesday?") is None


def test_roundup_naming_ai_products_alerts_with_only_that_line():
    body = ("NEW BUYER REQUESTS\n- Accounting & tax firm, payout up to $1,100,000: https://x/1\n"
            "- AI product company, payout up to $600,000: https://x/2\n- Game studio, payout up to $1,300,000: https://x/3\n")
    v = data_buyer_verdict(DV, "New buyer requests: up to $1.95M for company data", body)
    assert v["alert"] is True
    assert v["lines"] == ["- AI product company, payout up to $600,000: https://x/2"]


def test_roundup_without_ai_products_is_silent():
    body = "Consulting firms: license your engagement archive. Board decks, models, memos."
    v = data_buyer_verdict(DV, "Consulting firms: license your engagement archive for up to $500k", body)
    assert v["alert"] is False


def test_buyer_wanting_manually_written_code_is_silent():
    body = "We buy codebases from coding agent era teams, but only human-written code, no AI-generated commits."
    v = data_buyer_verdict(DV, "Software company request", body)
    assert v["alert"] is False


def test_anything_about_her_listing_always_alerts():
    v = data_buyer_verdict(DV, "You received an offer on your listing", "Open DataVendor to review it.")
    assert v["alert"] is True and v["why"] == "about your listing"


def test_platform_mail_never_becomes_a_hiring_deal():
    class R:
        from_email = DV
    assert _is_business_development_thread(R())


def test_all_zoho_folders_are_read_and_keys_never_collide():
    assert {"INBOX", "Spam", "Notification", "Newsletter", "Archive"} <= set(MAILBOX_FOLDERS["zoho"])
    d = ResponseDetector.__new__(ResponseDetector)
    d._mailbox_name = "zoho"
    keys = {d._uid_key(f, b"7", b"42") for f in MAILBOX_FOLDERS["zoho"]}
    assert len(keys) == len(MAILBOX_FOLDERS["zoho"])
    # old keys on disk stay valid
    assert d._uid_key("INBOX", b"7", b"42") == "zoho:inbox:7:uid42"
    assert d._uid_key("Spam", b"7", b"42") == "zoho:spam:7:uid42"
