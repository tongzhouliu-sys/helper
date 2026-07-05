import pytest
from prompts.loader import (
    InvalidVersionError,
    PromptLoader,
    PromptNotFoundError,
)

G6_NEGATIVE_LIST_MARKERS = [
    "never send anything automatically",
    "never attribute personality or motive",
    "never generate scores, rankings",
    "never relay one party's unconfirmed draft content",
    "never proactively push task reminders",
]

G3_LANGUAGE_HYGIENE_MARKERS = [
    "never carry attitude, emotion, sentiment, or personality-type attributes",
]


@pytest.fixture
def loader() -> PromptLoader:
    return PromptLoader()


# --- version parsing -----------------------------------------------------


@pytest.mark.parametrize("bad_version", ["1.0", "1", "v1.0.0", "1.0.0-beta", "latest", ""])
def test_invalid_version_raises_clearly(loader: PromptLoader, bad_version: str) -> None:
    with pytest.raises(InvalidVersionError, match=bad_version or "expected semver"):
        loader.load_system(bad_version)


def test_valid_semver_version_is_accepted(loader: PromptLoader) -> None:
    # Should not raise for a well-formed version, even one that doesn't exist
    # on disk (that's a separate, PromptNotFoundError, failure mode).
    with pytest.raises(PromptNotFoundError):
        loader.load_system("9.9.9")


# --- missing file errors --------------------------------------------------


def test_missing_system_version_raises_not_found(loader: PromptLoader) -> None:
    with pytest.raises(PromptNotFoundError, match="system"):
        loader.load_system("2.0.0")


def test_missing_task_template_raises_not_found(loader: PromptLoader) -> None:
    with pytest.raises(PromptNotFoundError):
        loader.load_task_template("u2_nonexistent_event_type", "1.0.0")


def test_missing_fewshot_language_raises_not_found(loader: PromptLoader) -> None:
    with pytest.raises(PromptNotFoundError, match="fr"):
        loader.load_fewshot("u2_issue_request", "fr", "1.0.0")


def test_missing_fewshot_version_raises_not_found(loader: PromptLoader) -> None:
    with pytest.raises(PromptNotFoundError):
        loader.load_fewshot("u2_issue_request", "zh", "9.9.9")


# --- loading real content --------------------------------------------------


def test_load_system_returns_content(loader: PromptLoader) -> None:
    content = loader.load_system("1.0.0")
    assert len(content) > 0


@pytest.mark.parametrize(
    "task_name",
    ["u2_issue_request", "u2_recognition", "u2_clarification", "u1_intent_normalization"],
)
def test_load_task_template_returns_content(loader: PromptLoader, task_name: str) -> None:
    content = loader.load_task_template(task_name, "1.0.0")
    assert len(content) > 0


@pytest.mark.parametrize("task_name", ["u2_issue_request", "u2_recognition", "u2_clarification"])
@pytest.mark.parametrize("lang", ["zh", "en"])
def test_load_fewshot_returns_content_for_each_event_type_and_language(
    loader: PromptLoader, task_name: str, lang: str
) -> None:
    content = loader.load_fewshot(task_name, lang, "1.0.0")
    assert len(content) > 0
    assert content.count("### Example") == 3, "each few-shot file must have exactly 3 examples"


# --- assembly + G6/G3 assertion (acceptance criterion) ---------------------


def test_assemble_produces_all_four_layers_for_u2(loader: PromptLoader) -> None:
    assembled = loader.assemble(
        task_name="u2_issue_request", lang="zh", space_context="Space: zh canonical, retrieved: []"
    )
    assert assembled.system
    assert assembled.task
    assert assembled.fewshot
    assert assembled.space_context
    for segment in (assembled.system, assembled.task, assembled.fewshot, assembled.space_context):
        assert segment in assembled.full_text


def test_u1_can_assemble_without_a_fewshot_layer(loader: PromptLoader) -> None:
    assembled = loader.assemble(task_name="u1_intent_normalization", lang="zh", with_fewshot=False)
    assert assembled.fewshot == ""
    assert assembled.system in assembled.full_text
    assert assembled.task in assembled.full_text


def test_rendered_system_layer_contains_all_five_g6_negative_list_items(
    loader: PromptLoader,
) -> None:
    system_text = loader.load_system("1.0.0").lower()
    missing = [marker for marker in G6_NEGATIVE_LIST_MARKERS if marker not in system_text]
    assert missing == [], f"system layer is missing G6 items: {missing}"


def test_rendered_system_layer_contains_g3_language_hygiene(loader: PromptLoader) -> None:
    system_text = loader.load_system("1.0.0").lower()
    missing = [marker for marker in G3_LANGUAGE_HYGIENE_MARKERS if marker not in system_text]
    assert missing == [], f"system layer is missing G3 hygiene rule: {missing}"


def test_assembled_prompt_for_u2_still_contains_all_five_g6_items(loader: PromptLoader) -> None:
    """The acceptance criterion is about the *rendered* system layer as it
    actually ships inside an assembled prompt, not just the raw file."""
    assembled = loader.assemble(task_name="u2_recognition", lang="en")
    full_text_lower = assembled.full_text.lower()
    missing = [marker for marker in G6_NEGATIVE_LIST_MARKERS if marker not in full_text_lower]
    assert missing == []
