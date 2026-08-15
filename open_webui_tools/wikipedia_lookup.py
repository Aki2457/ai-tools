"""
title: Wikipedia Lookup
author: ai-tools contributors
git_url: https://github.com/wheelofduri/ai-tools
description: Searches Wikipedia and returns concise public encyclopedia summaries.
required_open_webui_version: 0.4.0
requirements: httpx,pydantic
version: 1.0.0
licence: MIT
"""

from __future__ import annotations

from urllib.parse import quote

import httpx
from pydantic import BaseModel, Field


class Tools:
    """Open WebUI toolkit for short public-background lookups with source links."""

    class Valves(BaseModel):
        timeout_seconds: int = Field(default=10, ge=3, le=30, description="HTTP request timeout.")
        default_language: str = Field(default="en", description="Wikipedia language code used by default.")
        maximum_results: int = Field(default=5, ge=1, le=10, description="Maximum search results returned.")

    def __init__(self) -> None:
        self.valves = self.Valves()

    async def lookup_wikipedia(self, topic: str, language: str = "en") -> str:
        """
        Gets the lead summary of a Wikipedia topic and a direct source URL.

        :param topic: Exact topic or article title, for example "Ada Lovelace" or "Photosynthesis".
        :param language: Two-letter Wikipedia language code, such as "en", "es", "fr", or "de".
        :return: A short Markdown encyclopedia summary with a source link.
        """
        clean_topic = topic.strip()
        lang = self._language(language)
        if not clean_topic:
            return "Please provide a Wikipedia topic."
        encoded_topic = quote(clean_topic.replace(" ", "_"), safe="")
        url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{encoded_topic}"
        headers = {"User-Agent": "ai-tools-open-webui/1.0 (public reference lookup)"}
        try:
            async with httpx.AsyncClient(timeout=self.valves.timeout_seconds, follow_redirects=True, headers=headers) as client:
                response = await client.get(url)
                if response.status_code == 404:
                    return f"I could not find a Wikipedia article titled `{clean_topic}` in `{lang}`. Try `search_wikipedia`."
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPStatusError as exc:
            return f"Wikipedia returned HTTP {exc.response.status_code}. Please try again shortly."
        except httpx.RequestError as exc:
            return f"Could not reach Wikipedia: {exc.__class__.__name__}."

        title = data.get("title", clean_topic)
        extract = data.get("extract") or "Wikipedia did not provide a lead summary for this topic."
        page_url = data.get("content_urls", {}).get("desktop", {}).get("page")
        return "\n".join(
            [
                f"## {title}",
                "",
                extract,
                "",
                f"Source: [Wikipedia article]({page_url})" if page_url else "Source: Wikipedia REST summary API.",
            ]
        )

    async def search_wikipedia(self, query: str, language: str = "en") -> str:
        """
        Searches article titles and snippets on Wikipedia.

        :param query: Search phrase, for example "history of solar power".
        :param language: Two-letter Wikipedia language code, such as "en", "es", "fr", or "de".
        :return: A small, linked Markdown results list.
        """
        clean_query = query.strip()
        lang = self._language(language)
        if not clean_query:
            return "Please provide a search query."
        url = f"https://{lang}.wikipedia.org/w/rest.php/v1/search/page"
        headers = {"User-Agent": "ai-tools-open-webui/1.0 (public reference lookup)"}
        try:
            async with httpx.AsyncClient(timeout=self.valves.timeout_seconds, follow_redirects=True, headers=headers) as client:
                response = await client.get(url, params={"q": clean_query, "limit": self.valves.maximum_results})
                response.raise_for_status()
                pages = response.json().get("pages", [])
        except httpx.HTTPStatusError as exc:
            return f"Wikipedia returned HTTP {exc.response.status_code}. Please try again shortly."
        except httpx.RequestError as exc:
            return f"Could not reach Wikipedia: {exc.__class__.__name__}."

        if not pages:
            return f"No Wikipedia results found for `{clean_query}` in `{lang}`."
        lines = [f"## Wikipedia results — {clean_query}", ""]
        for page in pages:
            title = page.get("title", "Untitled")
            description = page.get("description") or page.get("excerpt") or "No description available."
            key = page.get("key") or title.replace(" ", "_")
            article = f"https://{lang}.wikipedia.org/wiki/{quote(key, safe='_()') }"
            lines.append(f"- [{title}]({article}) — {description}")
        return "\n".join(lines)

    def _language(self, value: str) -> str:
        candidate = (value or self.valves.default_language).strip().lower()
        return candidate if len(candidate) == 2 and candidate.isalpha() else self.valves.default_language
