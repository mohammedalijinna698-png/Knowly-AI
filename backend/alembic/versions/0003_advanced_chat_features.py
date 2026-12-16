"""Add pinned, folder, category to conversations and edited_at to messages

Revision ID: 0003_advanced_chat_features
Revises: 0002_prompt_templates
Create Date: 2026-12-08
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003_advanced_chat_features"
down_revision: Union[str, Sequence[str], None] = "0002_prompt_templates"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("conversations") as batch_op:
        batch_op.add_column(
            sa.Column("pinned", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(
            sa.Column("folder", sa.String(length=80), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "category",
                sa.String(length=60),
                nullable=False,
                server_default="General",
            )
        )
        batch_op.create_index("ix_conversations_folder", ["folder"], unique=False)
        batch_op.create_index("ix_conversations_category", ["category"], unique=False)

    with op.batch_alter_table("messages") as batch_op:
        batch_op.add_column(
            sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True)
        )


def downgrade() -> None:
    with op.batch_alter_table("messages") as batch_op:
        batch_op.drop_column("edited_at")

    with op.batch_alter_table("conversations") as batch_op:
        batch_op.drop_index("ix_conversations_category")
        batch_op.drop_index("ix_conversations_folder")
        batch_op.drop_column("category")
        batch_op.drop_column("folder")
        batch_op.drop_column("pinned")
