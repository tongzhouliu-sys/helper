"""Version-aware prompt loader assembling the four layers of 技术方案 §5.4.

Layer ② (space context: retrieval results, member language, address
habits) is not a static file — the caller supplies it at render time and
it is spliced in between layers ① and ③. Directory/naming conventions are
documented in packages/prompts/NAMING.md.
"""

import re
from dataclasses import dataclass
from pathlib import Path

TEMPLATES_DIR = Path(__file__).parent / "templates"
_VERSION_PATTERN = re.compile(r"^\d+\.\d+\.\d+$")


class PromptError(Exception):
    """Base error for prompt loading failures."""


class InvalidVersionError(PromptError):
    """A version string isn't a well-formed three-part semver (X.Y.Z)."""


class PromptNotFoundError(PromptError):
    """A requested template/version/language file doesn't exist on disk."""


def _validate_version(version: str) -> None:
    if not _VERSION_PATTERN.match(version):
        raise InvalidVersionError(f"invalid version {version!r}: expected semver X.Y.Z")


@dataclass(frozen=True)
class AssembledPrompt:
    system: str
    task: str
    fewshot: str
    space_context: str
    full_text: str


class PromptLoader:
    def __init__(self, templates_dir: Path | None = None) -> None:
        self._dir = templates_dir or TEMPLATES_DIR

    def _read(self, relative_path: Path) -> str:
        full_path = self._dir / relative_path
        if not full_path.is_file():
            raise PromptNotFoundError(f"prompt file not found: {relative_path}")
        return full_path.read_text(encoding="utf-8").strip()

    def load_system(self, version: str = "1.0.0") -> str:
        _validate_version(version)
        return self._read(Path("system") / f"{version}.md")

    def load_task_template(self, name: str, version: str = "1.0.0") -> str:
        _validate_version(version)
        return self._read(Path(name) / f"{version}.md")

    def load_fewshot(self, name: str, lang: str, version: str = "1.0.0") -> str:
        _validate_version(version)
        return self._read(Path("fewshot") / name / version / f"{lang}.md")

    def assemble(
        self,
        *,
        task_name: str,
        lang: str,
        space_context: str = "",
        system_version: str = "1.0.0",
        task_version: str = "1.0.0",
        with_fewshot: bool = True,
    ) -> AssembledPrompt:
        system = self.load_system(system_version)
        task = self.load_task_template(task_name, task_version)
        fewshot = self.load_fewshot(task_name, lang, task_version) if with_fewshot else ""

        segments = [segment for segment in (system, space_context, task, fewshot) if segment]
        return AssembledPrompt(
            system=system,
            task=task,
            fewshot=fewshot,
            space_context=space_context,
            full_text="\n\n---\n\n".join(segments),
        )
