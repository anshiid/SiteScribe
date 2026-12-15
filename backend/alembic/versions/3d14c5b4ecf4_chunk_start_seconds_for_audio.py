"""chunk start_seconds for audio

Revision ID: 3d14c5b4ecf4
Revises: ee5b211d12bc
Create Date: 2026-12-15 11:16:43.106733

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3d14c5b4ecf4'
down_revision: Union[str, Sequence[str], None] = 'ee5b211d12bc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("document_chunks", sa.Column("start_seconds", sa.Integer(), nullable=True))
    op.execute(
        "UPDATE document_chunks SET start_seconds = page_number, page_number = NULL "
        "WHERE document_id IN (SELECT id FROM documents WHERE file_type = 'audio')"
    )


def downgrade() -> None:
    op.execute("UPDATE document_chunks SET page_number = start_seconds WHERE start_seconds IS NOT NULL")
    with op.batch_alter_table("document_chunks", schema=None) as batch_op:
        batch_op.drop_column("start_seconds")
