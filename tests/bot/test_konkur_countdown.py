from datetime import UTC, date, datetime, timedelta

from app.bot.konkur_countdown import countdown_message
from app.workers.konkur_countdown import due_posts


def test_friday_slots_use_tehran_time_and_repeat_after_one_week() -> None:
    first_post_date = date(2026, 12, 10)
    channel_time = datetime(2026, 12, 11, 6, 30, tzinfo=UTC)
    group_time = datetime(2026, 12, 11, 10, 30, tzinfo=UTC)
    minute = timedelta(minutes=1)

    assert due_posts(channel_time - minute, first_post_date) == ()
    assert due_posts(channel_time, first_post_date) == (True,)
    assert due_posts(group_time - minute, first_post_date) == (True,)
    assert due_posts(group_time, first_post_date) == (True, False)
    for days in range(1, 7):
        assert due_posts(group_time + timedelta(days=days), first_post_date) == ()
    assert due_posts(group_time + timedelta(days=7), first_post_date) == (True, False)


def test_first_post_date_does_not_bypass_the_weekly_schedule() -> None:
    friday = date(2026, 12, 11)
    saturday = date(2026, 12, 12)
    assert due_posts(datetime(2026, 12, 12, 10, 30, tzinfo=UTC), saturday) == ()
    assert due_posts(datetime(2026, 12, 11, 6, 29, tzinfo=UTC), friday) == ()
    assert due_posts(datetime(2026, 12, 11, 6, 30, tzinfo=UTC), friday) == (True,)
    assert due_posts(datetime(2026, 12, 11, 10, 30, tzinfo=UTC), saturday) == ()


def test_countdown_layout_and_custom_emoji_order() -> None:
    now = datetime(2026, 12, 4, 6, 30, 2, tzinfo=UTC)
    channel, channel_entities = countdown_message(now, channel=True).render()
    group, group_entities = countdown_message(now, channel=False).render()

    channel_body, _, channel_footer = channel.rpartition(
        "\n─────────────────────────\n"
    )
    group_body, _, group_footer = group.rpartition("\n─────────────────────────\n")
    assert channel_body == group_body
    assert channel_footer == "#GodOfDarsBot\n👑@GodOfDars | خدای درس"
    assert group_footer == "👑 @GodOfDars"
    assert "روزشمار کنکور 1406 (تقریبی)" in channel_body
    assert channel_body.count("209 روز و 21 ساعت") == 2
    assert "209 روز و 5 ساعت" in channel_body
    assert "208 روز و 21 ساعت" in channel_body

    for entities in (channel_entities, group_entities):
        assert [e.custom_emoji_id for e in entities if e.type == "custom_emoji"] == [
            "5472026645659401564",
            *("5233186834338553862", "5877550431181213627") * 4,
            "5938125082260938878",
        ]
