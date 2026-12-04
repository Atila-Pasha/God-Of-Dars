from datetime import datetime

from aiogram.utils.formatting import Bold, CustomEmoji, HashTag, Text, TextLink

from app.core.config import settings

CHANNEL = "@GodOfDars"
PRIMARY_CHANNEL_ID = -1004453235612
DIVIDER = "─────────────────────────"


def _remaining(target: datetime, now: datetime) -> str:
    hours = max(0, int((target - now).total_seconds() // 3600))
    days, hours = divmod(hours, 24)
    return f"{days} روز و {hours} ساعت"


def _time_line(remaining: str, *, space_before_value: str = " ") -> Text:
    return Text(
        CustomEmoji("↩️", custom_emoji_id="5233186834338553862"),
        "| ",
        CustomEmoji("⏲", custom_emoji_id="5877550431181213627"),
        space_before_value,
        Bold(remaining),
    )


def countdown_message(now: datetime, *, channel: bool) -> Text:
    now = now.replace(second=0, microsecond=0)
    math_humanities = _remaining(settings.KONKUR_MATH_HUMANITIES_AT, now)
    art_languages = _remaining(settings.KONKUR_ART_LANGUAGES_AT, now)
    science = _remaining(settings.KONKUR_SCIENCE_AT, now)
    crown = CustomEmoji("👑", custom_emoji_id="5938125082260938878")
    channel_link = TextLink(CHANNEL, url="https://t.me/GodOfDars")
    footer = (
        Text(
            HashTag("#GodOfDarsBot"), "\n", crown, channel_link, " | ", Bold("خدای درس")
        )
        if channel
        else Text(crown, " ", channel_link)
    )
    return Text(
        CustomEmoji("🗓", custom_emoji_id="5472026645659401564"),
        " ",
        Bold("روزشمار کنکور 1406"),
        " (تقریبی)" if settings.KONKUR_COUNTDOWN_ESTIMATED else "",
        f"\n{DIVIDER}\n",
        "●  ",
        Bold("رشته ریاضی"),
        "\n",
        _time_line(math_humanities, space_before_value=""),
        "\n\n● ",
        Bold("رشته انسانی"),
        "\n",
        _time_line(math_humanities),
        "\n\n● ",
        Bold("رشته هنر"),
        "\n",
        Bold("● زبان‌های خارجی"),
        "\n",
        _time_line(art_languages),
        "\n\n● ",
        Bold("رشته تجربی"),
        "\n",
        _time_line(science),
        f"\n{DIVIDER}\n",
        footer,
    )
