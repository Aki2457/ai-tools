"""
title: Time Zone Assistant
author: ai-tools contributors
git_url: https://github.com/wheelofduri/ai-tools
description: Converts and compares IANA time zones using Python's standard library.
required_open_webui_version: 0.4.0
requirements: pydantic
version: 1.0.0
licence: MIT
"""

from __future__ import annotations

from datetime import datetime, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

from pydantic import BaseModel, Field


class Tools:
    """Open WebUI toolkit for reliable local-time and availability answers."""

    class Valves(BaseModel):
        default_time_zone: str = Field(
            default="UTC", description="IANA time zone used when a tool call does not specify one."
        )
        maximum_time_zone_matches: int = Field(
            default=25, ge=5, le=100, description="Maximum matching zone names returned by search."
        )

    def __init__(self) -> None:
        self.valves = self.Valves()

    async def time_in_zone(self, time_zone: str = "UTC") -> str:
        """
        Returns the current local date, time, UTC offset, and daylight-saving status for an IANA time zone.

        :param time_zone: An IANA time zone such as "Asia/Tokyo", "Europe/Paris", or "America/Chicago".
        :return: Markdown report describing the requested zone's current local time.
        """
        zone_name = (time_zone or self.valves.default_time_zone).strip()
        try:
            zone = ZoneInfo(zone_name)
        except ZoneInfoNotFoundError:
            return self._invalid_zone_message(zone_name)

        now = datetime.now(zone)
        offset = now.strftime("%z")
        readable_offset = f"UTC{offset[:3]}:{offset[3:]}" if offset else "UTC"
        dst = "in effect" if now.dst() and now.dst().total_seconds() != 0 else "not in effect"
        return "\n".join(
            [
                f"## Time — {zone_name}",
                f"**Local time:** {now.strftime('%A, %d %B %Y, %H:%M:%S')}",
                f"**UTC offset:** {readable_offset}",
                f"**Daylight saving time:** {dst}",
            ]
        )

    async def compare_time_zones(
        self,
        first_time_zone: str,
        second_time_zone: str,
        reference_hour_24: int = 9,
    ) -> str:
        """
        Compares two IANA time zones and translates a reference local working hour between them.

        :param first_time_zone: First IANA time zone, for example "America/New_York".
        :param second_time_zone: Second IANA time zone, for example "Europe/London".
        :param reference_hour_24: Hour from 0 to 23 in the first time zone to convert.
        :return: Markdown table comparing the zones and the converted hour.
        """
        if not 0 <= reference_hour_24 <= 23:
            return "`reference_hour_24` must be an integer between 0 and 23."
        try:
            first = ZoneInfo(first_time_zone.strip())
            second = ZoneInfo(second_time_zone.strip())
        except ZoneInfoNotFoundError as exc:
            return self._invalid_zone_message(str(exc))

        now_first = datetime.now(first)
        now_second = now_first.astimezone(second)
        reference = datetime.combine(now_first.date(), time(reference_hour_24), tzinfo=first)
        converted = reference.astimezone(second)
        delta_hours = (now_second.utcoffset() - now_first.utcoffset()).total_seconds() / 3600
        signed_delta = f"{delta_hours:+.1f} hours"

        return "\n".join(
            [
                "## Time-zone comparison",
                "",
                "| Detail | First zone | Second zone |",
                "| --- | --- | --- |",
                f"| IANA zone | {first_time_zone.strip()} | {second_time_zone.strip()} |",
                f"| Local time now | {now_first.strftime('%a %d %b, %H:%M')} | {now_second.strftime('%a %d %b, %H:%M')} |",
                f"| UTC offset | {now_first.strftime('%z')} | {now_second.strftime('%z')} |",
                "",
                f"**Conversion:** {reference.strftime('%H:%M on %a %d %b')} in `{first_time_zone.strip()}` is "
                f"**{converted.strftime('%H:%M on %a %d %b')}** in `{second_time_zone.strip()}`.",
                f"**Current difference:** `{second_time_zone.strip()}` is {signed_delta} relative to `{first_time_zone.strip()}`.",
            ]
        )

    async def list_matching_time_zones(self, query: str) -> str:
        """
        Lists canonical IANA time-zone names matching a city, country, or region keyword.

        :param query: A case-insensitive keyword, for example "berlin", "america", or "singapore".
        :return: A bounded list of matching IANA time-zone names.
        """
        needle = query.strip().lower()
        if len(needle) < 2:
            return "Please use at least two characters when searching time-zone names."
        matches = sorted(zone for zone in available_timezones() if needle in zone.lower())
        if not matches:
            return f"No IANA time-zone names matched `{query}`. Try a city, region, or country keyword."
        shown = matches[: self.valves.maximum_time_zone_matches]
        suffix = "" if len(shown) == len(matches) else f"\n\nShowing {len(shown)} of {len(matches)} matches."
        return "## Matching IANA time zones\n\n" + "\n".join(f"- `{zone}`" for zone in shown) + suffix

    @staticmethod
    def _invalid_zone_message(time_zone: str) -> str:
        return (
            f"`{time_zone}` is not a recognized IANA time zone. "
            "Use names such as `Asia/Singapore`, `Europe/London`, or `America/New_York`; "
            "you can use `list_matching_time_zones` to search."
        )
