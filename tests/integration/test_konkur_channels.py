from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import GetChat
from sqlalchemy import delete

from app.bot.handlers.channel_membership import observe_channel_post
from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.konkur_countdown import KonkurCountdownChannel
from app.models.konkur_countdown import KonkurCountdownDelivery as Delivery
from app.workers import konkur_channels, konkur_countdown

pytestmark = pytest.mark.skipif(
    not settings.DATABASE_URL.startswith("postgresql"),
    reason="countdown delivery deduplication requires PostgreSQL",
)


async def test_countdown_channels_are_deduplicated_and_checked_for_posting_rights(
    monkeypatch,
) -> None:
    now = datetime.now(UTC)
    day = now.astimezone(konkur_countdown.TEHRAN).date()
    base = -1000000000000 - uuid4().int % 1000000000
    main, extra, read_only, group = (base - i for i in range(4))
    legacy = "@CountDownTest"
    monkeypatch.setattr(konkur_channels, "PRIMARY_CHANNEL_ID", main)
    monkeypatch.setattr(konkur_countdown, "PRIMARY_CHANNEL_ID", main)
    monkeypatch.setattr(konkur_countdown, "CHANNEL", legacy)
    monkeypatch.setattr(
        settings,
        "KONKUR_COUNTDOWN_CHANNELS",
        f"@SecondChannel,{extra},{group}",
    )

    async def get_chat(chat_id):
        if chat_id in {"@SecondChannel", extra}:
            return SimpleNamespace(id=extra, type="channel")
        if chat_id == group:
            return SimpleNamespace(id=group, type="supergroup")
        raise TelegramBadRequest(
            GetChat(chat_id=chat_id), "Bad Request: chat not found"
        )

    async def get_chat_member(chat_id, user_id):
        return SimpleNamespace(
            status="administrator", can_post_messages=chat_id != read_only
        )

    async def send_message(**kwargs):
        return SimpleNamespace(message_id=222, entities=kwargs["entities"])

    bot = SimpleNamespace(
        id=1,
        get_chat=AsyncMock(side_effect=get_chat),
        get_chat_member=AsyncMock(side_effect=get_chat_member),
        send_message=AsyncMock(side_effect=send_message),
    )
    destinations = [f"channel:{chat_id}" for chat_id in (main, extra, read_only, group)]

    try:
        async with AsyncSessionLocal() as session, session.begin():
            session.add(Delivery(post_date=day, destination=legacy, message_id=117))
            await observe_channel_post(
                SimpleNamespace(chat=SimpleNamespace(id=read_only)), session
            )

        for _ in range(2):
            assert await konkur_countdown._enqueue_post(bot, now, channel=True)
            for destination in destinations:
                await konkur_countdown._deliver(bot, day, destination)

        bot.send_message.assert_awaited_once()
        assert bot.send_message.call_args.kwargs["chat_id"] == extra
        assert "#GodOfDarsBot" in bot.send_message.call_args.kwargs["text"]
        async with AsyncSessionLocal() as session:
            main_delivery, extra_delivery, denied, group_delivery = [
                await session.get(Delivery, (day, destination))
                for destination in destinations
            ]
            assert main_delivery.message_id == 117
            assert extra_delivery.message_id == 222
            assert denied.last_error == "Bot cannot publish in this channel"
            assert group_delivery is None
    finally:
        async with AsyncSessionLocal() as session, session.begin():
            await session.execute(
                delete(Delivery).where(
                    Delivery.post_date == day,
                    Delivery.destination.in_([legacy, *destinations]),
                )
            )
            await session.execute(
                delete(KonkurCountdownChannel).where(
                    KonkurCountdownChannel.telegram_chat_id.in_(
                        (main, extra, read_only)
                    )
                )
            )
