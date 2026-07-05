"""G1 migration static check (§3.4-G1, §0.2): scan Alembic migrations for
any table/column whose name carries the semantics of a G1-prohibited
supervision object — geolocation, scoring/rating, fines/penalties, or
work-hour/attendance tracking. Run in CI as a hard gate so such an object
can never reach the schema, not even by a well-meaning future migration.

    python -m infra.scripts.check_migrations_g1   # exit 1 on any hit

The banned set is identifier-level (whole-word, case-insensitive). The
household legitimately pays wages and coordinates schedules; G1 forbids
turning those into tracked *data objects* (打卡/定位/评分/罚款/工时), which
is exactly what a table or column named for them would be.
"""

import re
import sys
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).resolve().parents[1] / "alembic" / "versions"

#: Single semantic words that would encode a G1-prohibited object. Matched
#: against identifier word-parts (split on non-alphanumerics, incl. "_"), so
#: a compound column like `performance_score` or `gps_location` is caught
#: while ordinary words that merely contain a fragment ("define" vs "fine")
#: are not.
BANNED_TOKENS = frozenset(
    {
        # 定位 geolocation
        "geo",
        "geolocation",
        "gps",
        "latitude",
        "longitude",
        "location",
        "coordinates",
        # 评分 scoring / ranking
        "score",
        "scoring",
        "rating",
        "rank",
        "grade",
        "demerit",
        # 罚款 fines / penalties / deductions
        "fine",
        "fines",
        "penalty",
        "penalties",
        "punish",
        "deduction",
        # 打卡 attendance / clock
        "attendance",
        "clockin",
        "punch",
        "timesheet",
        "checkin",
        # 工时 work hours / duration
        "worktime",
        "overtime",
        "duration",
    }
)

_WORD = re.compile(r"[a-z0-9]+")


def _strip_comments(line: str) -> str:
    """Drop Python (#) and SQL (--) comments so compliance notes that name a
    field only to say it's absent ("no scoring field — G3") aren't flagged;
    only actual DDL identifiers are scanned."""
    for marker in ("#", "--"):
        idx = line.find(marker)
        if idx != -1:
            line = line[:idx]
    return line


def scan_text(text: str) -> list[tuple[int, str]]:
    """Return (line_number, token) for every banned identifier word-part in
    the non-comment portion of each line."""
    hits: list[tuple[int, str]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        for word in _WORD.findall(_strip_comments(line).lower()):
            if word in BANNED_TOKENS:
                hits.append((lineno, word))
    return hits


def scan_migrations(directory: Path = MIGRATIONS_DIR) -> dict[str, list[tuple[int, str]]]:
    violations: dict[str, list[tuple[int, str]]] = {}
    for path in sorted(directory.glob("*.py")):
        hits = scan_text(path.read_text(encoding="utf-8"))
        if hits:
            violations[path.name] = hits
    return violations


def main() -> int:
    violations = scan_migrations()
    if not violations:
        print(f"G1 migration check passed: no prohibited objects in {MIGRATIONS_DIR}")
        return 0
    print("G1 CHECK FAILED — prohibited supervision object(s) in migrations:", file=sys.stderr)
    for filename, hits in violations.items():
        for lineno, token in hits:
            print(f"  {filename}:{lineno}: banned token {token!r}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
