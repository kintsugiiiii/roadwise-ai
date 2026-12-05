"""Persist deleted and pinned state for chat sessions."""

import sqlalchemy as sa
from alembic import op

revision = "0003_session_lifecycle"
down_revision = "0002_user_avatar"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("sessions", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("sessions", sa.Column("pinned", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    op.drop_column("sessions", "pinned")
    op.drop_column("sessions", "deleted_at")
