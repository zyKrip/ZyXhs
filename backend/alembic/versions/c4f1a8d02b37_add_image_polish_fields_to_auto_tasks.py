"""add image polish fields to auto_tasks

Revision ID: c4f1a8d02b37
Revises: 60cd5c95fde1
Create Date: 2026-07-22 10:00:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c4f1a8d02b37'
down_revision: Union[str, None] = '60cd5c95fde1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('auto_tasks', schema=None) as batch_op:
        batch_op.add_column(sa.Column('image_polish_enabled', sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.add_column(sa.Column('image_polish_prompt', sa.Text(), nullable=False, server_default=''))


def downgrade() -> None:
    with op.batch_alter_table('auto_tasks', schema=None) as batch_op:
        batch_op.drop_column('image_polish_prompt')
        batch_op.drop_column('image_polish_enabled')
