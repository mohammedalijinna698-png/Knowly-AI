"""align legacy logs and summary edited timestamp

Revision ID: d990111cc820
Revises: 0004_cloud_multimodal_agents_admin
Create Date: 2026-12-14 21:55:00.119327
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd990111cc820'
down_revision: Union[str, Sequence[str], None] = '0004_cloud_multimodal_agents_admin'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if 'ai_usage_logs' in existing_tables:
        existing_indexes = {idx['name'] for idx in inspector.get_indexes('ai_usage_logs')}
        with op.batch_alter_table('ai_usage_logs', schema=None) as batch_op:
            for idx_name in (
                'ix_ai_usage_logs_created_at',
                'ix_ai_usage_logs_model',
                'ix_ai_usage_logs_operation',
                'ix_ai_usage_logs_provider',
                'ix_ai_usage_logs_status',
                'ix_ai_usage_logs_user_id',
            ):
                if idx_name in existing_indexes:
                    batch_op.drop_index(batch_op.f(idx_name))
        op.drop_table('ai_usage_logs')

    if 'error_logs' in existing_tables:
        existing_indexes = {idx['name'] for idx in inspector.get_indexes('error_logs')}
        with op.batch_alter_table('error_logs', schema=None) as batch_op:
            for idx_name in ('ix_error_logs_created_at', 'ix_error_logs_user_id'):
                if idx_name in existing_indexes:
                    batch_op.drop_index(batch_op.f(idx_name))
        op.drop_table('error_logs')

    if 'summaries' in existing_tables:
        summary_cols = {c['name'] for c in inspector.get_columns('summaries')}
        if 'edited_at' not in summary_cols:
            with op.batch_alter_table('summaries', schema=None) as batch_op:
                batch_op.add_column(sa.Column('edited_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if 'summaries' in existing_tables:
        summary_cols = {c['name'] for c in inspector.get_columns('summaries')}
        if 'edited_at' in summary_cols:
            with op.batch_alter_table('summaries', schema=None) as batch_op:
                batch_op.drop_column('edited_at')

    op.create_table('error_logs',
    sa.Column('id', sa.VARCHAR(length=36), nullable=False),
    sa.Column('user_id', sa.VARCHAR(length=36), nullable=True),
    sa.Column('endpoint', sa.VARCHAR(length=255), nullable=False),
    sa.Column('method', sa.VARCHAR(length=16), nullable=False),
    sa.Column('status_code', sa.INTEGER(), nullable=False),
    sa.Column('error_type', sa.VARCHAR(length=120), nullable=False),
    sa.Column('message', sa.TEXT(), nullable=False),
    sa.Column('created_at', sa.DATETIME(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('error_logs', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_error_logs_user_id'), ['user_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_error_logs_created_at'), ['created_at'], unique=False)

    op.create_table('ai_usage_logs',
    sa.Column('id', sa.VARCHAR(length=36), nullable=False),
    sa.Column('user_id', sa.VARCHAR(length=36), nullable=True),
    sa.Column('provider', sa.VARCHAR(length=40), nullable=False),
    sa.Column('model', sa.VARCHAR(length=120), nullable=False),
    sa.Column('operation', sa.VARCHAR(length=40), nullable=False),
    sa.Column('status', sa.VARCHAR(length=24), nullable=False),
    sa.Column('latency_ms', sa.INTEGER(), nullable=False),
    sa.Column('prompt_chars', sa.INTEGER(), nullable=False),
    sa.Column('completion_chars', sa.INTEGER(), nullable=False),
    sa.Column('error_message', sa.TEXT(), nullable=True),
    sa.Column('created_at', sa.DATETIME(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('ai_usage_logs', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_ai_usage_logs_user_id'), ['user_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_ai_usage_logs_status'), ['status'], unique=False)
        batch_op.create_index(batch_op.f('ix_ai_usage_logs_provider'), ['provider'], unique=False)
        batch_op.create_index(batch_op.f('ix_ai_usage_logs_operation'), ['operation'], unique=False)
        batch_op.create_index(batch_op.f('ix_ai_usage_logs_model'), ['model'], unique=False)
        batch_op.create_index(batch_op.f('ix_ai_usage_logs_created_at'), ['created_at'], unique=False)

    # ### end Alembic commands ###
