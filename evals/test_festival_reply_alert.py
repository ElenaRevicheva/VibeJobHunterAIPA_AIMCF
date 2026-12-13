"""A film festival's answer about MORTAL KOMBAT always reaches Telegram (12 Dec 2026, Elena: "I do not have time to
monitor my email"). FilmFreeway writes from noreply@, which the calendar skip drops, so without this rule an answer is lost.
"""
import pytest

from src.autonomous.response_detector import festival_reply_verdict, watched_reply_verdict

FF = "noreply@" "filmfreeway.com"


@pytest.mark.parametrize("festival", ["Muestra de Cine Erótico de Bogotá", "DELETE TV", "Cadence Video Poetry Festival"])
def test_selection_mail_alerts_as_yes(festival):
    v = festival_reply_verdict(FF, "FilmFreeway", "Judging Status Update",
                               f"Congratulations! MORTAL KOMBAT has been selected by {festival}.")
    assert v["alert"] and "YES" in v["why"] and v["tag"]


def test_rejection_alerts_as_no_even_when_it_says_selected():
    v = festival_reply_verdict(FF, "FilmFreeway", "Judging Status Update",
                               "Unfortunately MORTAL KOMBAT was not selected by DELETE TV. Congratulations to all.")
    assert v["alert"] and "NO" in v["why"]


def test_unknown_wording_still_alerts():
    v = festival_reply_verdict(FF, "FilmFreeway", "You have a new message", "DELETE TV sent you a message about your project.")
    assert v["alert"] and "open it" in v["why"]


def test_spanish_answer_from_a_private_address_alerts():
    v = festival_reply_verdict("equipo@" "gmail.com", "Muestra de Cine Erotico", "Selección oficial",
                               "Felicitaciones, tu película ha sido seleccionada.")
    assert v["alert"] and "YES" in v["why"]


def test_festival_domain_alerts():
    assert festival_reply_verdict("team@" "delete-tv.com", "Team", "Your film", "Hello Elena")["alert"]


@pytest.mark.parametrize("addr,subj", [
    (FF, "Checkout success"), (FF, "Create a Cinema-Ready DCP With FilmFreeway"),
    (FF, "Festival Spotlight: Las Vegas Indie Film Festival"), ("marketing@" "m.filmfreeway.com", "Filmmaking Lessons"),
])
def test_receipts_and_marketing_are_silent(addr, subj):
    v = festival_reply_verdict(addr, "FilmFreeway", subj, "Turn MORTAL KOMBAT into a DCP. DELETE TV. Congratulations")
    assert v["alert"] is False


def test_other_mail_is_left_alone():
    assert festival_reply_verdict("jane@" "acme-talent.com", "Jane", "You have been selected for an interview", "Hi") is None
    assert festival_reply_verdict("no-reply@" "vimeo.com", "Vimeo", "Your video is ready", "MORTAL KOMBAT") is None
    assert watched_reply_verdict(FF, "FilmFreeway", "Judging Status Update", "DELETE TV") is None


NIIO = "site@" "niio.email"


def test_niio_selection_alerts():
    v = festival_reply_verdict(NIIO, "Niio", "Niio Open Call - Art Program S1", "Congratulations! Your artwork AREAREA has been selected.")
    assert v["alert"] and "YES" in v["why"] and "Niio" in v["tag"]
    v = festival_reply_verdict("curatorial@" "niio.com", "Niio", "Your submission", "The curatorial team would like to talk.")
    assert v["alert"]


@pytest.mark.parametrize("subj,body", [
    ("Elena, Enjoy art every day with Niio", "Browse curated selections and our featured artcasts."),
    ("Artwork AREAREA finished processing on Niio", "Your artwork AREAREA has finished processing and is ready for your use."),
    ("Niio Open Call - Art Program S1 Submission", "Your application was submitted successfully. The organizers will review your submission."),
])
def test_niio_promotions_and_receipts_are_silent(subj, body):
    v = festival_reply_verdict(NIIO, "Niio Art", subj, body)
    assert v is None or v["alert"] is False
