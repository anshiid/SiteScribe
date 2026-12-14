"""rename tasks_found to items_found

Revision ID: ee5b211d12bc
Revises: ac4a7883c9f7
Create Date: 2026-12-14 19:00:15.391083

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'ee5b211d12bc'
down_revision: Union[str, Sequence[str], None] = 'ac4a7883c9f7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("extraction_runs", schema=None) as batch_op:
        batch_op.alter_column(
            "tasks_found", new_column_name="items_found",
            existing_type=sa.Integer(), existing_nullable=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("extraction_runs", schema=None) as batch_op:
        batch_op.alter_column(
            "items_found", new_column_name="tasks_found",
            existing_type=sa.Integer(), existing_nullable=False,
        )
