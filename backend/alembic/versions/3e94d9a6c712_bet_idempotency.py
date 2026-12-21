"""Add per-user bet idempotency keys.

Revision ID: 3e94d9a6c712
Revises: 8f4e05a1b6c8
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "3e94d9a6c712"
down_revision: Union[str, None] = "8f4e05a1b6c8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Batch mode also supports SQLite, which implements new constraints by
    # rebuilding the table. It is a no-op abstraction for regular databases.
    with op.batch_alter_table("bets") as batch_op:
        batch_op.add_column(sa.Column("idempotency_key", sa.String(length=128), nullable=True))
        batch_op.add_column(sa.Column("request_fingerprint", sa.String(length=64), nullable=True))
        batch_op.create_unique_constraint(
            "uq_bets_user_idempotency", ["user_id", "idempotency_key"]
        )


def downgrade() -> None:
    with op.batch_alter_table("bets") as batch_op:
        batch_op.drop_constraint("uq_bets_user_idempotency", type_="unique")
        batch_op.drop_column("request_fingerprint")
        batch_op.drop_column("idempotency_key")
