"""create user_activity table

Revision ID: e2f3a4b5c6d7
Revises: d1e2f3a4b5c6
Create Date: 2026-12-21 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "e2f3a4b5c6d7"
down_revision: Union[str, Sequence[str], None] = "d1e2f3a4b5c6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if "user_activity" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "user_activity",
        sa.Column("activity_date", sa.Date(), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("activity_date", "user_id"),
    )


def downgrade() -> None:
    if "user_activity" in sa.inspect(op.get_bind()).get_table_names():
        op.drop_table("user_activity")
