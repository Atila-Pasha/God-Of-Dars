from aiogram import F, Router
from aiogram.enums import ChatMemberStatus, ChatType
from aiogram.types import ChatMemberUpdated
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.group import Group
from app.repositories.group import GroupRepository

router = Router(name="group_membership")


@router.my_chat_member(
    F.chat.type.in_({ChatType.GROUP, ChatType.SUPERGROUP}), ~F.chat.is_direct_messages
)
async def track_bot_membership(event: ChatMemberUpdated, session: AsyncSession) -> None:
    member = event.new_chat_member
    active = member.status not in {ChatMemberStatus.LEFT, ChatMemberStatus.KICKED}
    if member.status == ChatMemberStatus.RESTRICTED:
        active = member.is_member

    if active:
        await GroupRepository().register_chat(
            session,
            telegram_chat_id=event.chat.id,
            title=event.chat.title or event.chat.username or "گروه بدون نام",
            username=event.chat.username,
        )
    else:
        await session.execute(
            update(Group)
            .where(Group.telegram_chat_id == event.chat.id)
            .values(is_active=False)
        )
