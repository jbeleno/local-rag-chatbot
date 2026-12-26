"""Providers: their address and who the user lets receive the questions

Revision ID: 8b2f4c6d9e10
Revises: 5d1c7a90e3b4
"""

import sqlalchemy as sa
from alembic import op

revision = "8b2f4c6d9e10"
down_revision = "5d1c7a90e3b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "provider_settings",
        sa.Column("provider", sa.String(40), primary_key=True),
        sa.Column("base_url", sa.String(500)),
        sa.Column("accepted_receiver", sa.String(255)),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
    )


def downgrade() -> None:
    op.drop_table("provider_settings")
