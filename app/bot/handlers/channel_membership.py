from aiogram import F, Router
from aiogram.enums import ChatType
from aiogram.types import ChatMemberUpdated, Message
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.konkur_countdown import KonkurCountdownChannel

router = Router(name="channel_membership")


async def _remember_channel(session: AsyncSession, chat_id: int) -> None:
    await session.execute(
        insert(KonkurCountdownChannel)
        .values(telegram_chat_id=chat_id)
        .on_conflict_do_nothing()
    )


@router.my_chat_member(F.chat.type == ChatType.CHANNEL)
async def observe_bot_membership(
    event: ChatMemberUpdated, session: AsyncSession
) -> None:
    await _remember_channel(session, event.chat.id)


@router.channel_post()
@router.edited_channel_post()
async def observe_channel_post(message: Message, session: AsyncSession) -> None:
    await _remember_channel(session, message.chat.id)
