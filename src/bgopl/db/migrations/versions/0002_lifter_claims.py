"""lifters and claims"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "lifters",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("sex", sa.String(1), nullable=False),
        sa.Column("name_key", sa.String(255), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_lifters"),
        sa.UniqueConstraint("sex", "name_key", name="uq_lifters_sex"),
    )
    op.create_table(
        "claims",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("lifter_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(8), server_default="pending", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(),
                  nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("decided_by", sa.Integer()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_claims_user_id_users",
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["lifter_id"], ["lifters.id"],
                                name="fk_claims_lifter_id_lifters", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["decided_by"], ["users.id"], name="fk_claims_decided_by_users",
                                ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_claims"),
    )
    op.create_index("uq_claims_active_user", "claims", ["user_id"], unique=True,
                    postgresql_where=sa.text("status IN ('pending', 'approved')"))
    op.create_index("uq_claims_approved_lifter", "claims", ["lifter_id"], unique=True,
                    postgresql_where=sa.text("status = 'approved'"))


def downgrade() -> None:
    op.drop_table("claims")
    op.drop_table("lifters")
