"""
title: Open-Meteo Weather
author: ai-tools contributors
git_url: https://github.com/wheelofduri/ai-tools
description: Returns local current weather and a concise daily forecast through Open-Meteo.
required_open_webui_version: 0.4.0
requirements: httpx,pydantic
version: 1.0.0
licence: MIT
"""

from __future__ import annotations

from typing import Any

import httpx
from pydantic import BaseModel, Field


WMO_DESCRIPTIONS = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Light snow",
    73: "Moderate snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Light rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Light snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with light hail",
    99: "Thunderstorm with heavy hail",
}


class Tools:
    """Open WebUI toolkit for a geocoded Open-Meteo forecast."""

    class Valves(BaseModel):
        timeout_seconds: int = Field(
            default=12, ge=3, le=30, description="HTTP timeout used for Open-Meteo requests."
        )
        max_forecast_days: int = Field(
            default=7, ge=1, le=16, description="Maximum forecast days the tool will request."
        )

    def __init__(self) -> None:
        self.valves = self.Valves()

    async def weather(
        self,
        location: str,
        forecast_days: int = 3,
        temperature_unit: str = "celsius",
    ) -> str:
        """
        Gets current conditions and a daily weather forecast for a place name.

        :param location: A city, region, or place such as "Lisbon" or "Seattle, Washington".
        :param forecast_days: Number of days to include, from 1 to 16.
        :param temperature_unit: Either "celsius" or "fahrenheit".
        :return: A concise Markdown weather report with an Open-Meteo source link.
        """
        clean_location = location.strip()
        if not clean_location:
            return "Please provide a location, for example `Seoul` or `Madrid, Spain`."

        days = max(1, min(int(forecast_days), self.valves.max_forecast_days))
        unit = temperature_unit.lower().strip()
        if unit not in {"celsius", "fahrenheit"}:
            return "`temperature_unit` must be either `celsius` or `fahrenheit`."

        try:
            async with httpx.AsyncClient(timeout=self.valves.timeout_seconds, follow_redirects=True) as client:
                geo_response = await client.get(
                    "https://geocoding-api.open-meteo.com/v1/search",
                    params={"name": clean_location, "count": 1, "language": "en", "format": "json"},
                )
                geo_response.raise_for_status()
                results = geo_response.json().get("results", [])
                if not results:
                    return f"I could not resolve `{clean_location}` to a location. Try adding a country or region."

                match = results[0]
                return await self._forecast_for_coordinates(
                    client=client,
                    latitude=float(match["latitude"]),
                    longitude=float(match["longitude"]),
                    label=self._location_label(match),
                    days=days,
                    unit=unit,
                )
        except httpx.HTTPStatusError as exc:
            return f"Weather service returned HTTP {exc.response.status_code}. Please try again shortly."
        except httpx.RequestError as exc:
            return f"Could not reach Open-Meteo: {exc.__class__.__name__}. Please try again shortly."
        except (KeyError, TypeError, ValueError) as exc:
            return f"Weather data could not be interpreted: {exc.__class__.__name__}."

    async def weather_by_coordinates(
        self,
        latitude: float,
        longitude: float,
        forecast_days: int = 3,
        temperature_unit: str = "celsius",
    ) -> str:
        """
        Gets current weather and a daily forecast for explicit WGS84 coordinates.

        :param latitude: Latitude from -90 to 90.
        :param longitude: Longitude from -180 to 180.
        :param forecast_days: Number of days to include, from 1 to 16.
        :param temperature_unit: Either "celsius" or "fahrenheit".
        :return: A concise Markdown weather report with a source link.
        """
        if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
            return "Latitude must be between -90 and 90, and longitude between -180 and 180."
        days = max(1, min(int(forecast_days), self.valves.max_forecast_days))
        unit = temperature_unit.lower().strip()
        if unit not in {"celsius", "fahrenheit"}:
            return "`temperature_unit` must be either `celsius` or `fahrenheit`."
        try:
            async with httpx.AsyncClient(timeout=self.valves.timeout_seconds, follow_redirects=True) as client:
                return await self._forecast_for_coordinates(
                    client=client,
                    latitude=latitude,
                    longitude=longitude,
                    label=f"{latitude:.4f}, {longitude:.4f}",
                    days=days,
                    unit=unit,
                )
        except httpx.HTTPStatusError as exc:
            return f"Weather service returned HTTP {exc.response.status_code}. Please try again shortly."
        except httpx.RequestError as exc:
            return f"Could not reach Open-Meteo: {exc.__class__.__name__}. Please try again shortly."
        except (KeyError, TypeError, ValueError) as exc:
            return f"Weather data could not be interpreted: {exc.__class__.__name__}."

    async def _forecast_for_coordinates(
        self,
        client: httpx.AsyncClient,
        latitude: float,
        longitude: float,
        label: str,
        days: int,
        unit: str,
    ) -> str:
        params = {
            "latitude": latitude,
            "longitude": longitude,
            "timezone": "auto",
            "forecast_days": days,
            "temperature_unit": unit,
            "wind_speed_unit": "kmh",
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum,sunrise,sunset",
        }
        response = await client.get("https://api.open-meteo.com/v1/forecast", params=params)
        response.raise_for_status()
        data = response.json()
        current = data["current"]
        daily = data["daily"]
        temp_unit = data.get("current_units", {}).get("temperature_2m", "°C")
        wind_unit = data.get("current_units", {}).get("wind_speed_10m", "km/h")
        condition = WMO_DESCRIPTIONS.get(current.get("weather_code"), "Unknown conditions")

        report = [
            f"## Weather — {label}",
            f"**As of:** {current.get('time', 'unknown local time')} ({data.get('timezone_abbreviation', data.get('timezone', 'local time'))})",
            (
                f"**Now:** {condition}; {current.get('temperature_2m')} {temp_unit} "
                f"(feels like {current.get('apparent_temperature')} {temp_unit}), "
                f"humidity {current.get('relative_humidity_2m')}%, wind {current.get('wind_speed_10m')} {wind_unit}."
            ),
            "",
            "| Date | Conditions | Low / High | Rain chance | Rain total |",
            "| --- | --- | --- | --- | --- |",
        ]
        for index, date in enumerate(daily["time"]):
            description = WMO_DESCRIPTIONS.get(daily["weather_code"][index], "Unknown conditions")
            report.append(
                f"| {date} | {description} | {daily['temperature_2m_min'][index]} / {daily['temperature_2m_max'][index]} {temp_unit} | "
                f"{daily['precipitation_probability_max'][index]}% | {daily['precipitation_sum'][index]} mm |"
            )
        report.extend(
            [
                "",
                f"Source: [Open-Meteo forecast](https://open-meteo.com/en/docs?latitude={latitude}&longitude={longitude}).",
            ]
        )
        return "\n".join(report)

    @staticmethod
    def _location_label(result: dict[str, Any]) -> str:
        parts = [result.get("name"), result.get("admin1"), result.get("country")]
        return ", ".join(str(item) for item in parts if item)
