"""Create users, projects, sessions and usage tables."""
from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("users",
        sa.Column("user_id", sa.String(80), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(32), nullable=False, server_default="member"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("email"),
    )
    op.create_index("ix_users_email", "users", ["email"])
    op.execute("INSERT INTO users (user_id, email, password_hash, role, is_active) VALUES ('system', 'system@roadwise.local', 'disabled', 'admin', TRUE)")
    op.create_table("sessions",
        sa.Column("session_id", sa.String(180), primary_key=True),
        sa.Column("owner_id", sa.String(80), sa.ForeignKey("users.user_id"), nullable=False),
        sa.Column("messages_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("title", sa.String(240), nullable=False, server_default="新会话"),
        sa.Column("started", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_sessions_owner_id", "sessions", ["owner_id"])
    op.create_table("projects",
        sa.Column("project_id", sa.String(180), primary_key=True),
        sa.Column("owner_id", sa.String(80), sa.ForeignKey("users.user_id"), nullable=False),
        sa.Column("state_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_projects_owner_id", "projects", ["owner_id"])
    op.create_table("usage_stats",
        sa.Column("owner_id", sa.String(80), sa.ForeignKey("users.user_id"), primary_key=True),
        sa.Column("name", sa.String(80), primary_key=True),
        sa.Column("value", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_table("usage_stats")
    op.drop_index("ix_projects_owner_id", table_name="projects")
    op.drop_table("projects")
    op.drop_index("ix_sessions_owner_id", table_name="sessions")
    op.drop_table("sessions")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
