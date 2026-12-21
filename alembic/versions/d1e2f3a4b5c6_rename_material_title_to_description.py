"""rename materials.title to description

Revision ID: d1e2f3a4b5c6
Revises: ccd9f5e1e473
Create Date: 2026-12-21 00:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "d1e2f3a4b5c6"
down_revision: Union[str, Sequence[str], None] = "ccd9f5e1e473"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if "materials" not in sa.inspect(op.get_bind()).get_table_names():
        return
    columns = {col["name"] for col in sa.inspect(op.get_bind()).get_columns("materials")}
    if "title" in columns and "description" not in columns:
        op.alter_column(
            "materials",
            "title",
            new_column_name="description",
            existing_type=sa.String(),
            existing_nullable=False,
        )


def downgrade() -> None:
    if "materials" not in sa.inspect(op.get_bind()).get_table_names():
        return
    columns = {col["name"] for col in sa.inspect(op.get_bind()).get_columns("materials")}
    if "description" in columns and "title" not in columns:
        op.alter_column(
            "materials",
            "description",
            new_column_name="title",
            existing_type=sa.String(),
            existing_nullable=False,
        )
