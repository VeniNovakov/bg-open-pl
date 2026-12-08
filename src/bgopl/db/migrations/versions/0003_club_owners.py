"""clubs, owners, requests, moves and the audit log"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def _fk(table, column, target, on_delete="CASCADE"):
    return sa.ForeignKeyConstraint([column], [f"{target}.id"],
                                   name=f"fk_{table}_{column}_{target}", ondelete=on_delete)


def _created(name="created_at"):
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(),
                     nullable=False)


def _status():
    return sa.Column("status", sa.String(8), server_default="pending", nullable=False)


def upgrade() -> None:
    op.create_table(
        "clubs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("name_key", sa.String(255), nullable=False),
        sa.Column("added_on_site", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_clubs"),
        sa.UniqueConstraint("name_key", name="uq_clubs_name_key"),
    )
    op.create_table(
        "club_aliases",
        sa.Column("name_key", sa.String(255), nullable=False),
        sa.Column("club_id", sa.Integer(), nullable=False),
        _fk("club_aliases", "club_id", "clubs"),
        sa.PrimaryKeyConstraint("name_key", name="pk_club_aliases"),
    )
    op.create_table(
        "club_owners",
        sa.Column("club_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        _fk("club_owners", "club_id", "clubs"),
        _fk("club_owners", "user_id", "users"),
        sa.PrimaryKeyConstraint("club_id", "user_id", name="pk_club_owners"),
    )
    op.create_table(
        "club_requests",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("club_id", sa.Integer()),
        sa.Column("new_name", sa.String(255)),
        _status(),
        _created(),
        _fk("club_requests", "user_id", "users"),
        _fk("club_requests", "club_id", "clubs"),
        sa.PrimaryKeyConstraint("id", name="pk_club_requests"),
    )
    op.create_table(
        "club_moves",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("lifter_id", sa.Integer(), nullable=False),
        sa.Column("from_club_id", sa.Integer(), nullable=False),
        sa.Column("to_club_id", sa.Integer(), nullable=False),
        sa.Column("moved_on", sa.Date(), nullable=False),
        _status(),
        sa.Column("requested_by", sa.Integer()),
        _created(),
        _fk("club_moves", "lifter_id", "lifters"),
        _fk("club_moves", "from_club_id", "clubs"),
        _fk("club_moves", "to_club_id", "clubs"),
        _fk("club_moves", "requested_by", "users", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_club_moves"),
    )
    op.create_index("uq_club_moves_pending_lifter", "club_moves", ["lifter_id"], unique=True,
                    postgresql_where=sa.text("status = 'pending'"))
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer()),
        sa.Column("action", sa.String(500), nullable=False),
        _created("at"),
        _fk("audit_log", "user_id", "users", "SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_audit_log"),
    )


def downgrade() -> None:
    for table in ("audit_log", "club_moves", "club_requests", "club_owners", "club_aliases",
                  "clubs"):
        op.drop_table(table)
