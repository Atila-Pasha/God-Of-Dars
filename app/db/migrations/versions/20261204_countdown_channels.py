"""Remember Telegram channels discovered by the bot."""

import sqlalchemy as sa
from alembic import op

revision = "20261204_countdown_channels"
down_revision = "20261204_konkur_countdown"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "konkur_countdown_channels",
        sa.Column(
            "telegram_chat_id", sa.BigInteger(), primary_key=True, autoincrement=False
        ),
    )


def downgrade() -> None:
    op.drop_table("konkur_countdown_channels")
