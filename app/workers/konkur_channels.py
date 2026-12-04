import logging

from aiogram import Bot
from aiogram.enums import ChatType
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
)
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.bot.konkur_countdown import CHANNEL, PRIMARY_CHANNEL_ID
from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.bot_settings import BotSettings
from app.models.daily_quest import DailyQuest
from app.models.konkur_countdown import KonkurCountdownChannel
from app.models.required_channel import RequiredChannel
from app.services.subscription_service import SubscriptionService

logger = logging.getLogger(__name__)


async def discover_countdown_channels(bot: Bot) -> tuple[set[int], bool]:
    async with AsyncSessionLocal() as session:
        known_ids = set(
            await session.scalars(select(KonkurCountdownChannel.telegram_chat_id))
        )
        required = await session.execute(
            select(RequiredChannel.telegram_id, RequiredChannel.username)
        )
        legacy = await session.execute(
            select(
                BotSettings.required_channel_telegram_id,
                BotSettings.required_channel_username,
            )
        )
        quest_metadata = await session.scalars(
            select(DailyQuest.quest_metadata).where(
                DailyQuest.quest_type == "JOIN_CHANNEL"
            )
        )
        candidates = {
            *settings.KONKUR_COUNTDOWN_CHANNELS.split(","),
            *(str(chat_id or username or "") for chat_id, username in required),
            *(str(chat_id or username or "") for chat_id, username in legacy),
            *(
                str((metadata or {}).get("channel") or "")
                for metadata in quest_metadata
            ),
        }

    channel_ids = known_ids | {PRIMARY_CHANNEL_ID}
    complete = True
    for candidate in sorted(candidates):
        if not SubscriptionService.is_valid_channel_identifier(candidate):
            continue
        normalized = SubscriptionService.telegram_chat_id(candidate)
        if normalized.casefold() == CHANNEL.casefold():
            continue
        identifier = (
            int(normalized) if normalized.removeprefix("-").isdigit() else normalized
        )
        if identifier in channel_ids:
            continue
        try:
            chat = await bot.get_chat(identifier)
        except (TelegramBadRequest, TelegramForbiddenError) as exc:
            logger.info(
                "Countdown channel reference %s unavailable: %s",
                identifier,
                exc.message,
            )
        except (TelegramAPIError, TimeoutError) as exc:
            complete = False
            logger.warning(
                "Countdown channel lookup for %s will retry: %s", identifier, exc
            )
        else:
            if chat.type == ChatType.CHANNEL:
                channel_ids.add(chat.id)

    if new_ids := channel_ids - known_ids:
        async with AsyncSessionLocal() as session, session.begin():
            await session.execute(
                insert(KonkurCountdownChannel)
                .values([{"telegram_chat_id": chat_id} for chat_id in sorted(new_ids)])
                .on_conflict_do_nothing()
            )
    return channel_ids, complete
