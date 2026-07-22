"""add ai_personas table and auto_tasks.persona_id

Revision ID: d8e2b91f4a55
Revises: c4f1a8d02b37
Create Date: 2026-07-22 12:00:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd8e2b91f4a55'
down_revision: Union[str, None] = 'c4f1a8d02b37'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'ai_personas',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=64), nullable=False),
        sa.Column('bio', sa.Text(), nullable=False, server_default=''),
        sa.Column('tone', sa.String(length=512), nullable=False, server_default=''),
        sa.Column('audience', sa.String(length=512), nullable=False, server_default=''),
        sa.Column('extra_instruction', sa.Text(), nullable=False, server_default=''),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_ai_personas_user_id'), 'ai_personas', ['user_id'], unique=False)
    with op.batch_alter_table('auto_tasks', schema=None) as batch_op:
        batch_op.add_column(sa.Column('persona_id', sa.Integer(), nullable=True))
        batch_op.create_foreign_key('fk_auto_tasks_persona_id', 'ai_personas', ['persona_id'], ['id'])


def downgrade() -> None:
    with op.batch_alter_table('auto_tasks', schema=None) as batch_op:
        batch_op.drop_constraint('fk_auto_tasks_persona_id', type_='foreignkey')
        batch_op.drop_column('persona_id')
    op.drop_index(op.f('ix_ai_personas_user_id'), table_name='ai_personas')
    op.drop_table('ai_personas')
