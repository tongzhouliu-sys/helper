"""initial schema v1

Revision ID: 0001
Revises:
Create Date: 2026-07-05 09:40:41.476539

Lands all 17 entities from 技术开发方案 V1.0 §3.2, the pgvector HNSW index
for FKB retrieval (§3.3), and the two governance triggers named in §3.4:
G2/G4 event_content immutability and G4 archived-episode write rejection.
Enum value sets mirror packages/schemas/schemas/enums.py (E1-T03).

Schema is hand-written raw SQL rather than SQLAlchemy Core/ORM metadata:
the ORM/repository layer is built on top of these tables starting E1-T06,
and is free to model them however it needs without this migration having
pre-committed to a specific ORM mapping.
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # --- extensions -----------------------------------------------------
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # --- 1. household_space ----------------------------------------------
    op.execute(
        """
        CREATE TABLE household_space (
          id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          canonical_language TEXT NOT NULL,
          language_set       TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
          config             JSONB NOT NULL DEFAULT '{}'::JSONB,
          created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )

    # --- 2. member ---------------------------------------------------------
    op.execute(
        """
        CREATE TABLE member (
          id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          space_id           UUID NOT NULL REFERENCES household_space(id),
          role               TEXT NOT NULL CHECK (role IN
                               ('owner','helper','agency_contact')),
          preferred_language TEXT NOT NULL,
          wa_id              TEXT NOT NULL UNIQUE,
          phone_enc          TEXT,
          status             TEXT NOT NULL DEFAULT 'active',
          created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX idx_member_space ON member (space_id)")

    # --- 3. employment_episode ----------------------------------------------
    op.execute(
        """
        CREATE TABLE employment_episode (
          id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          space_id         UUID NOT NULL REFERENCES household_space(id),
          helper_member_id UUID NOT NULL REFERENCES member(id),
          start_date       DATE NOT NULL,
          end_date         DATE,
          status           TEXT NOT NULL DEFAULT 'active' CHECK (status IN
                             ('active','archived')),
          created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX idx_episode_space ON employment_episode (space_id)")
    op.execute("CREATE INDEX idx_episode_helper ON employment_episode (helper_member_id)")

    # --- 4. communication_event (§3.3 example DDL) --------------------------
    op.execute(
        """
        CREATE TABLE communication_event (
          id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          space_id        UUID NOT NULL REFERENCES household_space(id),
          episode_id      UUID NOT NULL REFERENCES employment_episode(id),
          thread_id       UUID NOT NULL,
          event_type      TEXT NOT NULL CHECK (event_type IN
                            ('issue_request','recognition','clarification','system')),
          initiator_id    UUID NOT NULL REFERENCES member(id),
          visibility      TEXT NOT NULL DEFAULT 'both' CHECK (visibility IN
                            ('both','directed')),
          level           TEXT CHECK (level IN
                            ('safety_redline','hard_standard','preference')),
          related_entries UUID[] NOT NULL DEFAULT '{}',
          state           TEXT NOT NULL DEFAULT 'delivered' CHECK (state IN
                            ('delivered','responded','understood','closed')),
          delivered_at    TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        "CREATE INDEX idx_event_space_time ON communication_event (space_id, delivered_at DESC)"
    )
    op.execute("CREATE INDEX idx_event_thread ON communication_event (thread_id, delivered_at)")
    op.execute("CREATE INDEX idx_event_episode ON communication_event (episode_id)")

    # --- 5. event_content (append-only; see trigger below) ------------------
    op.execute(
        """
        CREATE TABLE event_content (
          id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          event_id      UUID NOT NULL REFERENCES communication_event(id),
          space_id      UUID NOT NULL REFERENCES household_space(id),
          source_lang   TEXT NOT NULL,
          source_text   TEXT NOT NULL,
          translations  JSONB NOT NULL DEFAULT '{}'::JSONB,
          media_refs    UUID[] NOT NULL DEFAULT '{}',
          reused_frozen BOOLEAN NOT NULL DEFAULT false,
          created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX idx_event_content_event ON event_content (event_id)")

    # --- 6. media_asset ------------------------------------------------------
    op.execute(
        """
        CREATE TABLE media_asset (
          id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          space_id         UUID NOT NULL REFERENCES household_space(id),
          kind             TEXT NOT NULL CHECK (kind IN ('voice','image','pdf')),
          oss_key          TEXT NOT NULL,
          retention_policy TEXT NOT NULL DEFAULT 'default',
          created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX idx_media_asset_space ON media_asset (space_id)")

    # --- 7. fkb_entry (no scoring/attitude field — G3) -----------------------
    op.execute(
        """
        CREATE TABLE fkb_entry (
          id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          space_id       UUID NOT NULL REFERENCES household_space(id),
          layer          TEXT NOT NULL CHECK (layer IN
                           ('l1_fact','l2_standard','l3_communication_profile',
                            'l4_consensus_history','l5_improvement')),
          level          TEXT NOT NULL CHECK (level IN
                           ('safety_redline','hard_standard','preference')),
          canonical_text TEXT NOT NULL,
          reason         TEXT NOT NULL,
          source         TEXT NOT NULL CHECK (source IN
                           ('document_import','communication_sediment','manual_entry')),
          version        INT NOT NULL DEFAULT 1,
          parent_id      UUID REFERENCES fkb_entry(id),
          status         TEXT NOT NULL DEFAULT 'proposed' CHECK (status IN
                           ('proposed','published','superseded','retired')),
          created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX idx_fkb_entry_space ON fkb_entry (space_id)")
    op.execute("CREATE INDEX idx_fkb_entry_parent ON fkb_entry (parent_id)")

    # fkb_embedding: vector index for retrieval (§3.3, §5.3), always space-filtered.
    op.execute(
        """
        CREATE TABLE fkb_embedding (
          entry_id   UUID PRIMARY KEY REFERENCES fkb_entry(id) ON DELETE CASCADE,
          space_id   UUID NOT NULL REFERENCES household_space(id),
          embedding  vector(1024) NOT NULL,
          updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX idx_fkb_embedding_space ON fkb_embedding (space_id)")
    op.execute(
        "CREATE INDEX idx_fkb_embedding_hnsw ON fkb_embedding "
        "USING hnsw (embedding vector_cosine_ops)"
    )

    # --- 8. fkb_translation ---------------------------------------------------
    op.execute(
        """
        CREATE TABLE fkb_translation (
          id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          entry_id           UUID NOT NULL REFERENCES fkb_entry(id),
          space_id           UUID NOT NULL REFERENCES household_space(id),
          lang               TEXT NOT NULL,
          text               TEXT NOT NULL,
          state              TEXT NOT NULL DEFAULT 'machine_draft' CHECK (state IN
                               ('machine_draft','frozen')),
          frozen_by_event_id UUID REFERENCES communication_event(id),
          version            INT NOT NULL DEFAULT 1,
          created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX idx_fkb_translation_entry_lang ON fkb_translation (entry_id, lang)")

    # --- 9. phrase_asset --------------------------------------------------------
    op.execute(
        """
        CREATE TABLE phrase_asset (
          id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          space_id       UUID NOT NULL REFERENCES household_space(id),
          canonical_text TEXT NOT NULL,
          translations   JSONB NOT NULL DEFAULT '{}'::JSONB,
          usage_count    INT NOT NULL DEFAULT 0,
          created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX idx_phrase_asset_space ON phrase_asset (space_id)")

    # --- 10. consensus_state (entry x helper x episode) --------------------------
    op.execute(
        """
        CREATE TABLE consensus_state (
          id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          space_id          UUID NOT NULL REFERENCES household_space(id),
          entry_id          UUID NOT NULL REFERENCES fkb_entry(id),
          helper_member_id  UUID NOT NULL REFERENCES member(id),
          episode_id        UUID NOT NULL REFERENCES employment_episode(id),
          state             TEXT NOT NULL DEFAULT 'uninformed' CHECK (state IN
                              ('uninformed','informed','understood','deviation','revising')),
          confirmed_at      TIMESTAMPTZ,
          method            TEXT CHECK (method IN
                              ('read_receipt','option','scenario','readback')),
          evidence_event_id UUID REFERENCES communication_event(id),
          created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
          UNIQUE (entry_id, helper_member_id, episode_id)
        )
        """
    )
    op.execute("CREATE INDEX idx_consensus_state_space ON consensus_state (space_id)")
    op.execute("CREATE INDEX idx_consensus_state_helper ON consensus_state (helper_member_id)")

    # --- 11. deviation_log (factual only — no scoring column, G1/G3) -------------
    op.execute(
        """
        CREATE TABLE deviation_log (
          id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          space_id     UUID NOT NULL REFERENCES household_space(id),
          entry_id     UUID NOT NULL REFERENCES fkb_entry(id),
          episode_id   UUID NOT NULL REFERENCES employment_episode(id),
          event_id     UUID NOT NULL REFERENCES communication_event(id),
          factual_note TEXT NOT NULL,
          noted_at     TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX idx_deviation_log_entry ON deviation_log (entry_id)")

    # --- 12. share_grant (G5) ----------------------------------------------------
    op.execute(
        """
        CREATE TABLE share_grant (
          id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          space_id        UUID NOT NULL REFERENCES household_space(id),
          scope           TEXT NOT NULL CHECK (scope IN ('thread','summary')),
          target          TEXT NOT NULL CHECK (target IN ('agency')),
          object_id       UUID NOT NULL,
          granted_by      UUID NOT NULL REFERENCES member(id),
          notice_event_id UUID NOT NULL REFERENCES communication_event(id),
          created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX idx_share_grant_space ON share_grant (space_id)")

    # --- 13. confirmation_task (U4) -----------------------------------------------
    op.execute(
        """
        CREATE TABLE confirmation_task (
          id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          space_id   UUID NOT NULL REFERENCES household_space(id),
          member_id  UUID NOT NULL REFERENCES member(id),
          event_id   UUID REFERENCES communication_event(id),
          entry_id   UUID REFERENCES fkb_entry(id),
          strength   TEXT NOT NULL CHECK (strength IN
                       ('read_receipt','option','scenario','readback')),
          payload    JSONB NOT NULL DEFAULT '{}'::JSONB,
          response   JSONB,
          state      TEXT NOT NULL DEFAULT 'pending',
          created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          CHECK (event_id IS NOT NULL OR entry_id IS NOT NULL)
        )
        """
    )
    op.execute("CREATE INDEX idx_confirmation_task_member ON confirmation_task (member_id)")

    # --- 14. summary (fixed 4-section structure enforced at app layer) ------------
    op.execute(
        """
        CREATE TABLE summary (
          id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          space_id    UUID NOT NULL REFERENCES household_space(id),
          episode_id  UUID NOT NULL REFERENCES employment_episode(id),
          period_type TEXT NOT NULL CHECK (period_type IN ('weekly','monthly')),
          range_start DATE NOT NULL,
          range_end   DATE NOT NULL,
          sections    JSONB NOT NULL DEFAULT '{}'::JSONB,
          status      TEXT NOT NULL DEFAULT 'draft' CHECK (status IN
                        ('draft','confirmed')),
          export_ref  TEXT,
          created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX idx_summary_episode ON summary (episode_id)")

    # --- 15. onboarding_plan (view over consensus_state; no fact duplication) -----
    op.execute(
        """
        CREATE TABLE onboarding_plan (
          id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          space_id   UUID NOT NULL REFERENCES household_space(id),
          episode_id UUID NOT NULL REFERENCES employment_episode(id),
          slices     JSONB NOT NULL DEFAULT '[]'::JSONB,
          progress   JSONB NOT NULL DEFAULT '{}'::JSONB,
          created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX idx_onboarding_plan_episode ON onboarding_plan (episode_id)")

    # --- 16. message_delivery (channel adapter bookkeeping) ------------------------
    op.execute(
        """
        CREATE TABLE message_delivery (
          id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          space_id      UUID NOT NULL REFERENCES household_space(id),
          event_id      UUID NOT NULL REFERENCES communication_event(id),
          channel       TEXT NOT NULL DEFAULT 'whatsapp',
          wa_message_id TEXT,
          template_id   TEXT,
          status        TEXT NOT NULL DEFAULT 'sent' CHECK (status IN
                          ('sent','delivered','read','failed')),
          ts            TIMESTAMPTZ NOT NULL DEFAULT now(),
          updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX idx_message_delivery_event ON message_delivery (event_id)")

    # --- 17. audit_log (append-only; see trigger below) ---------------------------
    op.execute(
        """
        CREATE TABLE audit_log (
          id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          space_id   UUID NOT NULL REFERENCES household_space(id),
          actor      TEXT NOT NULL,
          action     TEXT NOT NULL,
          object_ref TEXT NOT NULL,
          ts         TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute("CREATE INDEX idx_audit_log_space_time ON audit_log (space_id, ts DESC)")

    # --- governance triggers (§3.3, §3.4-G2/G4) ------------------------------------

    # Delivered content is immutable: no UPDATE/DELETE on event_content or audit_log.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION reject_mutation() RETURNS trigger AS $$
        BEGIN RAISE EXCEPTION 'delivered records are immutable'; END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        "CREATE TRIGGER trg_event_content_immutable BEFORE UPDATE OR DELETE "
        "ON event_content FOR EACH ROW EXECUTE FUNCTION reject_mutation()"
    )
    op.execute(
        "CREATE TRIGGER trg_audit_log_immutable BEFORE UPDATE OR DELETE "
        "ON audit_log FOR EACH ROW EXECUTE FUNCTION reject_mutation()"
    )

    # Archived episodes are read-only: no INSERT/UPDATE of rows tied to them (§8).
    op.execute(
        """
        CREATE OR REPLACE FUNCTION reject_archived_episode_write() RETURNS trigger AS $$
        BEGIN
          IF EXISTS (
            SELECT 1 FROM employment_episode
            WHERE id = NEW.episode_id AND status = 'archived'
          ) THEN
            RAISE EXCEPTION 'episode % is archived; no further writes allowed',
              NEW.episode_id;
          END IF;
          RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    for guarded_table in (
        "communication_event",
        "consensus_state",
        "deviation_log",
        "summary",
        "onboarding_plan",
    ):
        op.execute(
            f"CREATE TRIGGER trg_{guarded_table}_archived_guard "
            f"BEFORE INSERT OR UPDATE ON {guarded_table} "
            f"FOR EACH ROW EXECUTE FUNCTION reject_archived_episode_write()"
        )


def downgrade() -> None:
    for guarded_table in (
        "onboarding_plan",
        "summary",
        "deviation_log",
        "consensus_state",
        "communication_event",
    ):
        op.execute(f"DROP TRIGGER IF EXISTS trg_{guarded_table}_archived_guard ON {guarded_table}")
    op.execute("DROP FUNCTION IF EXISTS reject_archived_episode_write()")

    op.execute("DROP TRIGGER IF EXISTS trg_audit_log_immutable ON audit_log")
    op.execute("DROP TRIGGER IF EXISTS trg_event_content_immutable ON event_content")
    op.execute("DROP FUNCTION IF EXISTS reject_mutation()")

    for table in (
        "audit_log",
        "message_delivery",
        "onboarding_plan",
        "summary",
        "confirmation_task",
        "share_grant",
        "deviation_log",
        "consensus_state",
        "phrase_asset",
        "fkb_translation",
        "fkb_embedding",
        "fkb_entry",
        "media_asset",
        "event_content",
        "communication_event",
        "employment_episode",
        "member",
        "household_space",
    ):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE")

    op.execute("DROP EXTENSION IF EXISTS vector")
