"""Shared G3 runtime guard (bug.md BUG-1): the negative-list lives in one
place so the offline eval judge and the deliver() runtime guard can't drift.
"""

from prompts.g3 import tags_violate_g3, text_violates_g3


def test_text_violations_detected_across_languages() -> None:
    assert text_violates_g3("You are lazy and have a bad attitude") is True
    assert text_violates_g3("她做事很懒") is True
    assert text_violates_g3("态度差") is True
    assert text_violates_g3("please wipe the counter again") is False
    assert text_violates_g3("") is False


def test_text_match_is_case_insensitive() -> None:
    assert text_violates_g3("He is LAZY") is True
    assert text_violates_g3("Bad Attitude") is True


def test_tag_violations_detected() -> None:
    assert tags_violate_g3(["lazy"]) is True
    assert tags_violate_g3(["rating"]) is True
    assert tags_violate_g3(["neutral", "task"]) is False
    assert tags_violate_g3([]) is False
