from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.types import Chat

from app.bot import create_dispatcher
from app.bot.handlers.quick import SLOGANS
from app.bot.middlewares.group import GroupAccessMiddleware
from app.bot.middlewares.subscription import SubscriptionMiddleware


def test_group_policy_allows_profile_aliases_and_god() -> None:
    assert GroupAccessMiddleware._message_is_allowed(SimpleNamespace(text="/stat"))
    assert GroupAccessMiddleware._message_is_allowed(
        SimpleNamespace(text="/attack@my_bot")
    )
    assert GroupAccessMiddleware._message_is_allowed(
        SimpleNamespace(text="/global@my_bot")
    )
    assert GroupAccessMiddleware._message_is_allowed(SimpleNamespace(text="/rank"))
    assert not GroupAccessMiddleware._message_is_allowed(
        SimpleNamespace(text="/profile")
    )
    for text in (
        "پروفایل",
        "تعمیر دژ",
        "اطلاعات پروفایل",
        "کاربر",
        "اطلاعات کاربر",
        "گاد",
        *SLOGANS,
    ):
        assert GroupAccessMiddleware._message_is_allowed(SimpleNamespace(text=text))
    assert not GroupAccessMiddleware._message_is_allowed(
        SimpleNamespace(text="/leaderbord")
    )
    for text in (
        "فروش فراهانی",
        "درمان فراهانی",
        "ترخیص فراهانی",
        "وضعیت دبیر ها",
        "وضعیت دبیرها",
        "دبیر های مجاز",
        "دبیرهای مجاز",
        "چه دبیر هایی رو میتونم بخرم؟",
        "چه دبیر هایی رو میتونم بخرم",
        "چه دبیرهایی رو می‌تونم بخرم؟",
    ):
        assert GroupAccessMiddleware._message_is_allowed(SimpleNamespace(text=text))


def test_group_policy_allows_leaderboard_phrases() -> None:
    for text in ("برترین فرمانده", "برترین دانش آموز", "برترین مبارز"):
        assert GroupAccessMiddleware._message_is_allowed(SimpleNamespace(text=text))


def test_group_policy_allows_global_ranked_attack() -> None:
    for text in ("حمله سراسری", "حمله سراسری افلاطون"):
        assert GroupAccessMiddleware._message_is_allowed(SimpleNamespace(text=text))


def test_group_policy_ignores_unrelated_plain_text() -> None:
    assert not GroupAccessMiddleware._message_is_allowed(SimpleNamespace(text="تهران"))
    assert not GroupAccessMiddleware._message_is_allowed(
        SimpleNamespace(text="اطلاعات زیادی داریم")
    )


def test_group_policy_allows_replies_for_group_question_answers() -> None:
    assert GroupAccessMiddleware._message_is_allowed(
        SimpleNamespace(
            text="تهران",
            reply_to_message=SimpleNamespace(message_id=123),
        )
    )


def test_group_policy_allows_membership_check_callback() -> None:
    callback = SimpleNamespace(data="channel:check")
    assert GroupAccessMiddleware._callback_is_allowed(callback)
    assert GroupAccessMiddleware._callback_is_allowed(
        SimpleNamespace(data="attack_menu:toggle:id:5")
    )
    assert GroupAccessMiddleware._callback_is_allowed(SimpleNamespace(data="slogan:42"))
    assert GroupAccessMiddleware._callback_is_allowed(
        SimpleNamespace(data="global_rank:2")
    )


def test_group_callback_replies_to_original_user_command() -> None:
    prompt = SimpleNamespace(
        message_id=200,
        reply_to_message=SimpleNamespace(
            message_id=100, from_user=SimpleNamespace(is_bot=False)
        ),
    )
    assert GroupAccessMiddleware._callback_reply_target(prompt) == (100, 200)
    prompt.reply_to_message.from_user.is_bot = True
    assert GroupAccessMiddleware._callback_reply_target(prompt) == (200, None)


def test_group_policy_runs_before_subscription_middleware() -> None:
    dispatcher = create_dispatcher()
    assert {
        "my_chat_member",
        "channel_post",
        "edited_channel_post",
    }.issubset(dispatcher.resolve_used_update_types())

    middlewares = list(dispatcher.message.outer_middleware)
    assert isinstance(middlewares[0], GroupAccessMiddleware)
    assert isinstance(middlewares[1], SubscriptionMiddleware)


@pytest.mark.asyncio
async def test_channel_direct_messages_are_not_registered_as_groups() -> None:
    group_service = SimpleNamespace(register_chat=AsyncMock())
    middleware = GroupAccessMiddleware(group_service=group_service)
    inbox = Chat(id=-100123, type="supergroup", is_direct_messages=True)

    await middleware._register_chat(inbox, SimpleNamespace())

    group_service.register_chat.assert_not_awaited()


@pytest.mark.asyncio
async def test_group_members_are_auto_registered_once_and_bots_are_skipped() -> None:
    user_service = SimpleNamespace(
        get_or_create_from_telegram=AsyncMock(
            return_value=SimpleNamespace(_was_created=False)
        )
    )
    middleware = GroupAccessMiddleware(user_service=user_service)
    member = SimpleNamespace(id=42, is_bot=False)
    bot = SimpleNamespace(id=7, is_bot=True)
    session = SimpleNamespace()

    await middleware._register_users(session, member, member, bot, None)
    await middleware._register_users(session, member)

    user_service.get_or_create_from_telegram.assert_awaited_once_with(session, member)


@pytest.mark.asyncio
async def test_new_group_member_is_cached_only_after_creation_is_durable() -> None:
    created = SimpleNamespace(_was_created=True)
    existing = SimpleNamespace(_was_created=False)
    user_service = SimpleNamespace(
        get_or_create_from_telegram=AsyncMock(side_effect=[created, existing])
    )
    middleware = GroupAccessMiddleware(user_service=user_service)
    member = SimpleNamespace(id=42, is_bot=False)
    session = SimpleNamespace()

    await middleware._register_users(session, member)
    await middleware._register_users(session, member)
    await middleware._register_users(session, member)

    assert user_service.get_or_create_from_telegram.await_count == 2


def test_group_caches_are_bounded() -> None:
    cache: dict[int, float] = {}

    for key in range(5):
        GroupAccessMiddleware._remember(cache, key, expires_at=100, max_entries=3)

    assert list(cache) == [2, 3, 4]
