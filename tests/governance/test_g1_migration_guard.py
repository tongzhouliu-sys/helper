"""G1 — no supervision objects (§3.4-G1): the migration static check keeps
geo/score/fine/attendance/work-hour tables and columns out of the schema.
The real migrations are clean; a crafted migration naming a banned object
is flagged (the acceptance case).
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "infra" / "scripts"))

import check_migrations_g1 as check  # noqa: E402


def test_real_migrations_are_clean() -> None:
    assert check.scan_migrations() == {}


def test_banned_column_is_flagged() -> None:
    crafted = 'op.execute("CREATE TABLE t (id UUID, performance_score INT, gps_location TEXT)")'
    hits = {token for _lineno, token in check.scan_text(crafted)}
    assert "score" in hits
    assert "gps" in hits or "location" in hits


def test_compliance_comments_are_not_flagged() -> None:
    # A note that a field is deliberately absent must not trip the guard.
    assert check.scan_text("# no scoring/attitude field — G3") == []
    assert check.scan_text("    -- factual only, no penalty column") == []
