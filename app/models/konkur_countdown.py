from datetime import date, datetime

from sqlalchemy import BigInteger, Date, DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class KonkurCountdownChannel(Base):
    __tablename__ = "konkur_countdown_channels"

    telegram_chat_id: Mapped[int] = mapped_column(
        BigInteger, primary_key=True, autoincrement=False
    )


class KonkurCountdownDelivery(Base):
    __tablename__ = "konkur_countdown_deliveries"

    post_date: Mapped[date] = mapped_column(Date, primary_key=True)
    destination: Mapped[str] = mapped_column(String(32), primary_key=True)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    message_id: Mapped[int | None] = mapped_column(BigInteger)
    last_error: Mapped[str | None] = mapped_column(Text)
