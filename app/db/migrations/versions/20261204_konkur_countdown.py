"""Track daily Konkur countdown deliveries per Telegram destination."""

import sqlalchemy as sa
from alembic import op

revision = "20261204_konkur_countdown"
down_revision = "20261110_chess_games"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "konkur_countdown_deliveries",
        sa.Column("post_date", sa.Date(), primary_key=True),
        sa.Column("destination", sa.String(32), primary_key=True),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True)),
        sa.Column("message_id", sa.BigInteger()),
        sa.Column("last_error", sa.Text()),
    )


def downgrade() -> None:
    op.drop_table("konkur_countdown_deliveries")
