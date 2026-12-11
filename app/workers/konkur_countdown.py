from __future__ import annotations

import asyncio
import logging
from calendar import SATURDAY
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from aiogram import Bot
from aiogram.enums import ChatMemberStatus
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramMigrateToChat,
    TelegramRetryAfter,
)
from aiogram.types import LinkPreviewOptions
from sqlalchemy import literal, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.custom_emojis import (
    reset_persist_group_message,
    set_persist_group_message,
)
from app.bot.konkur_countdown import CHANNEL, PRIMARY_CHANNEL_ID, countdown_message
from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models.group import Group
from app.models.konkur_countdown import KonkurCountdownDelivery as Delivery
from app.repositories.group import GroupRepository
from app.workers.konkur_channels import discover_countdown_channels

logger = logging.getLogger(__name__)
TEHRAN = ZoneInfo("Asia/Tehran")
POST_TIMES = {True: time(10), False: time(14)}
POLL_SECONDS = 15
CHANNEL_PREFIX = "channel:"
INACCESSIBLE_GROUP_ERRORS = {
    "bad request: chat not found",
    "bad request: channel direct messages topic must be specified",
    "forbidden: the group chat was deleted",
}


def due_posts(now: datetime, first_post_date: date) -> tuple[bool, ...]:
    local = now.astimezone(TEHRAN)
    if local.date() < first_post_date or local.weekday() != SATURDAY:
        return ()
    return tuple(
        channel
        for channel, post_time in POST_TIMES.items()
        if local.time() >= post_time
    )


async def _enqueue(
    session: AsyncSession, now: datetime, destinations: list[str]
) -> None:
    if destinations:
        await session.execute(
            insert(Delivery)
            .values(
                [
                    {
                        "post_date": now.astimezone(TEHRAN).date(),
                        "destination": destination,
                        "next_attempt_at": now,
                    }
                    for destination in destinations
                ]
            )
            .on_conflict_do_nothing()
        )


async def _enqueue_post(bot: Bot, now: datetime, *, channel: bool) -> bool:
    if channel:
        channel_ids, complete = await discover_countdown_channels(bot)
        destinations = [f"{CHANNEL_PREFIX}{chat_id}" for chat_id in sorted(channel_ids)]
    else:
        complete = True

    async with AsyncSessionLocal() as session, session.begin():
        if channel:
            # The original channel was keyed by its username. Carry today's
            # delivery forward under its stable ID before enqueueing any posts.
            await session.execute(
                insert(Delivery)
                .from_select(
                    [
                        "post_date",
                        "destination",
                        "next_attempt_at",
                        "message_id",
                        "last_error",
                    ],
                    select(
                        Delivery.post_date,
                        literal(f"{CHANNEL_PREFIX}{PRIMARY_CHANNEL_ID}"),
                        Delivery.next_attempt_at,
                        Delivery.message_id,
                        Delivery.last_error,
                    ).where(
                        Delivery.post_date == now.astimezone(TEHRAN).date(),
                        Delivery.destination == CHANNEL,
                    ),
                )
                .on_conflict_do_nothing()
            )
        else:
            group_ids = await session.scalars(
                select(Group.telegram_chat_id)
                .where(Group.is_active.is_(True))
                .order_by(Group.id)
            )
            destinations = [str(chat_id) for chat_id in group_ids]
        await _enqueue(session, now, destinations)
    logger.info(
        "Konkur countdown %s scheduled for %s destination(s)",
        "channels" if channel else "groups",
        len(destinations),
    )
    return complete


async def _deliver(bot: Bot, post_date: date, destination: str) -> None:
    async with AsyncSessionLocal() as session, session.begin():
        delivery = await session.scalar(
            select(Delivery)
            .where(
                Delivery.post_date == post_date,
                Delivery.destination == destination,
                Delivery.next_attempt_at <= datetime.now(UTC),
            )
            .with_for_update(skip_locked=True)
        )
        if delivery is None:
            return

        channel = destination.startswith(CHANNEL_PREFIX)
        chat_id = int(destination.removeprefix(CHANNEL_PREFIX))
        groups = GroupRepository()
        group = (
            await groups.get_by_telegram_chat_id(session, chat_id)
            if not channel
            else None
        )
        delivery.next_attempt_at = None
        if not channel and (group is None or not group.is_active):
            delivery.last_error = "Group is no longer active"
            return

        now = datetime.now(UTC)
        persistence = set_persist_group_message()
        try:
            if channel:
                member = await bot.get_chat_member(chat_id, bot.id)
                if member.status != ChatMemberStatus.CREATOR and not (
                    member.status == ChatMemberStatus.ADMINISTRATOR
                    and member.can_post_messages
                ):
                    delivery.last_error = "Bot cannot publish in this channel"
                    logger.info(
                        "Konkur countdown to %s: %s", destination, delivery.last_error
                    )
                    return
            message = await bot.send_message(
                chat_id=chat_id,
                link_preview_options=LinkPreviewOptions(is_disabled=True),
                **countdown_message(now, channel=channel).as_kwargs(),
            )
        except TelegramMigrateToChat as exc:
            if group is not None:
                await groups.register_chat(
                    session,
                    telegram_chat_id=exc.migrate_to_chat_id,
                    title=group.title,
                    username=group.username,
                )
                group.is_active = False
                await _enqueue(session, now, [str(exc.migrate_to_chat_id)])
            delivery.last_error = f"Group migrated to {exc.migrate_to_chat_id}"
        except (TelegramBadRequest, TelegramForbiddenError) as exc:
            delivery.last_error = exc.message
            reason = exc.message.lower()
            if group is not None and (
                reason in INACCESSIBLE_GROUP_ERRORS
                or (
                    isinstance(exc, TelegramForbiddenError)
                    and ("kicked" in reason or "not a member" in reason)
                )
            ):
                group.is_active = False
        except TelegramRetryAfter as exc:
            delivery.last_error = exc.message
            delivery.next_attempt_at = datetime.now(UTC) + timedelta(
                seconds=exc.retry_after
            )
        except (TelegramAPIError, TimeoutError) as exc:
            delivery.last_error = str(exc)
            delivery.next_attempt_at = datetime.now(UTC) + timedelta(minutes=5)
        else:
            delivery.message_id = message.message_id
            delivery.last_error = None
            emoji_count = sum(
                entity.type == "custom_emoji" for entity in message.entities or ()
            )
            if emoji_count != 10:
                logger.warning(
                    "Konkur countdown to %s retained %s of 10 custom emoji",
                    destination,
                    emoji_count,
                )
            if channel:
                logger.info(
                    "Konkur countdown channel %s message %s",
                    chat_id,
                    message.message_id,
                )
        finally:
            reset_persist_group_message(persistence)

        if delivery.last_error:
            logger.warning(
                "Konkur countdown to %s: %s", destination, delivery.last_error
            )


async def _deliver_due(bot: Bot, now: datetime) -> None:
    post_date = now.astimezone(TEHRAN).date()
    async with AsyncSessionLocal() as session:
        destinations = (
            await session.scalars(
                select(Delivery.destination)
                .where(
                    Delivery.post_date == post_date,
                    Delivery.destination != CHANNEL,
                    Delivery.next_attempt_at <= now,
                )
                .order_by(Delivery.destination.desc())
            )
        ).all()
    for destination in destinations:
        if datetime.now(TEHRAN).date() != post_date:
            break
        await _deliver(bot, post_date, destination)
        await asyncio.sleep(settings.TELEGRAM_SEND_DELAY)


async def run_konkur_countdown(bot: Bot, first_post_date: date) -> None:
    scheduled: set[bool] = set()
    scheduled_date = None
    last_exam = max(
        settings.KONKUR_MATH_HUMANITIES_AT,
        settings.KONKUR_ART_LANGUAGES_AT,
        settings.KONKUR_SCIENCE_AT,
    )
    while (now := datetime.now(TEHRAN)) < last_exam:
        try:
            if scheduled_date != now.date():
                scheduled_date = now.date()
                scheduled.clear()
            due = due_posts(now, first_post_date)
            for channel in due:
                if channel not in scheduled and await _enqueue_post(
                    bot, now, channel=channel
                ):
                    scheduled.add(channel)
            if due:
                await _deliver_due(bot, now)
        except Exception:
            logger.exception("Konkur countdown worker failed; retrying")
        # Wake on time, even if an earlier batch shifted the polling cadence.
        await asyncio.sleep(POLL_SECONDS - datetime.now(UTC).timestamp() % POLL_SECONDS)
