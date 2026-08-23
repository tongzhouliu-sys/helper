"""G3 language-hygiene negative-list — the single source of truth shared by
the offline eval judge (`prompts.evals.judge`) and the runtime deliver()
guard (`worker.deliver.deliver`), so the two can never drift (bug.md BUG-1).

G3 forbids language that evaluates the *person* (attitude / personality /
emotional state) rather than the task. The tag set covers structured
`tone_flags`; the text markers cover free text that leaks the same
judgement into the delivered message body.
"""

from collections.abc import Iterable

#: Structured tone tags that name a person trait rather than a task.
_G3_TAG_BLACKLIST = frozenset(
    {"lazy", "attitude", "bad_attitude", "uncooperative", "personality", "score", "rating"}
)

#: Free-text markers (any language) that signal the same person judgement.
_G3_TEXT_MARKERS = ("懒", "态度差", "不听话", "lazy", "bad attitude", "stupid")


def tags_violate_g3(tags: Iterable[str]) -> bool:
    """True if any structured tone tag is on the G3 blacklist."""
    return bool({str(t).lower() for t in tags} & _G3_TAG_BLACKLIST)


def text_violates_g3(text: str) -> bool:
    """True if the free text contains a G3-forbidden judgement marker."""
    lowered = text.lower()
    return any(marker.lower() in lowered for marker in _G3_TEXT_MARKERS)
