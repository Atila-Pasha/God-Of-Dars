from datetime import UTC, date, datetime

from app.bot.konkur_countdown import countdown_message
from app.workers.konkur_countdown import due_posts


def test_launch_is_immediate_then_uses_tehran_time() -> None:
    launch = date(2026, 12, 4)
    assert due_posts(datetime(2026, 12, 3, 20, 29, tzinfo=UTC), launch) == ()
    assert due_posts(datetime(2026, 12, 3, 20, 30, tzinfo=UTC), launch) == (
        True,
        False,
    )
    assert due_posts(datetime(2026, 12, 5, 6, 29, tzinfo=UTC), launch) == ()
    assert due_posts(datetime(2026, 12, 5, 6, 30, tzinfo=UTC), launch) == (True,)
    assert due_posts(datetime(2026, 12, 5, 10, 29, tzinfo=UTC), launch) == (True,)
    assert due_posts(datetime(2026, 12, 5, 10, 30, tzinfo=UTC), launch) == (
        True,
        False,
    )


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
