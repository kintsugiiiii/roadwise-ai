"""Store each account's avatar in PostgreSQL."""

import sqlalchemy as sa
from alembic import op

revision = "0002_user_avatar"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("avatar_data_url", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "avatar_data_url")
