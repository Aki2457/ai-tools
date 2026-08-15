"""
title: Public URL Metadata
author: ai-tools contributors
git_url: https://github.com/wheelofduri/ai-tools
description: Retrieves bounded title and description metadata from public HTTP(S) pages.
required_open_webui_version: 0.4.0
requirements: httpx,pydantic
version: 1.0.0
licence: MIT
"""

from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
from html import unescape
from typing import Optional
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, Field


class Tools:
    """Inspect public web-page metadata without allowing local-network or file targets."""

    class Valves(BaseModel):
        timeout_seconds: int = Field(default=12, ge=3, le=30, description="HTTP request timeout.")
        maximum_bytes: int = Field(default=300_000, ge=20_000, le=1_000_000, description="Maximum response body bytes inspected.")
        user_agent: str = Field(default="ai-tools-open-webui/1.0 (metadata inspection)", description="User-Agent header sent to public pages.")

    def __init__(self) -> None:
        self.valves = self.Valves()

    async def inspect_url(self, url: str) -> str:
        """
        Fetches title, description, canonical URL, HTTP status, and a short text preview from a public page.

        :param url: Fully qualified public URL beginning with https:// or http://.
        :return: Bounded Markdown metadata. Localhost, private IP ranges, and non-HTTP schemes are rejected.
        """
        clean_url = url.strip()
        validation_error = await self._validate_public_url(clean_url)
        if validation_error:
            return validation_error

        headers = {"User-Agent": self.valves.user_agent, "Accept": "text/html,application/xhtml+xml"}
        try:
            async with httpx.AsyncClient(timeout=self.valves.timeout_seconds, follow_redirects=False, headers=headers) as client:
                response = await client.get(clean_url)
                redirect_note = ""
                if 300 <= response.status_code < 400 and response.headers.get("location"):
                    return (
                        f"The page returned HTTP {response.status_code} and redirects to `{response.headers['location']}`. "
                        "Redirects are not followed by this tool; inspect the destination as a new public URL."
                    )
                response.raise_for_status()
                content_type = response.headers.get("content-type", "")
                if "html" not in content_type.lower():
                    return f"The URL returned `{content_type or 'an unspecified content type'}`, not an HTML page. HTTP status: {response.status_code}."
                raw = response.content[: self.valves.maximum_bytes].decode(response.encoding or "utf-8", errors="replace")
                if len(response.content) > self.valves.maximum_bytes:
                    redirect_note = f"\n\n*Only the first {self.valves.maximum_bytes:,} response bytes were inspected.*"
        except httpx.HTTPStatusError as exc:
            return f"The URL returned HTTP {exc.response.status_code}."
        except httpx.RequestError as exc:
            return f"Could not retrieve the URL: {exc.__class__.__name__}."

        title = self._extract_tag(raw, "title") or "No title found"
        description = self._extract_meta(raw, "description") or self._extract_meta(raw, "og:description") or "No description found"
        canonical = self._extract_link(raw, "canonical") or clean_url
        preview = self._text_preview(raw)
        return "\n".join(
            [
                "## Public URL metadata",
                f"**Requested URL:** {clean_url}",
                f"**HTTP status:** {response.status_code}",
                f"**Title:** {title}",
                f"**Description:** {description}",
                f"**Canonical URL:** {canonical}",
                "",
                "**Text preview:**",
                preview or "(No readable text was found.)",
            ]
        ) + redirect_note

    async def _validate_public_url(self, value: str) -> str:
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"}:
            return "Only fully qualified `http://` and `https://` URLs are allowed."
        if not parsed.hostname:
            return "The URL must include a hostname."
        host = parsed.hostname.rstrip(".").lower()
        if host == "localhost" or host.endswith(".localhost"):
            return "Localhost targets are not allowed."
        try:
            addresses = await self._resolve(host)
        except socket.gaierror:
            return "The hostname could not be resolved."
        if not addresses:
            return "The hostname did not resolve to a public address."
        for address in addresses:
            if self._is_non_public(address):
                return "URLs resolving to private, loopback, link-local, multicast, reserved, or unspecified addresses are not allowed."
        return ""

    @staticmethod
    async def _resolve(host: str) -> set[str]:
        loop = asyncio.get_running_loop()
        info = await loop.getaddrinfo(host, None, type=socket.SOCK_STREAM)
        return {item[4][0] for item in info}

    @staticmethod
    def _is_non_public(address: str) -> bool:
        ip = ipaddress.ip_address(address)
        return not ip.is_global

    @staticmethod
    def _extract_tag(html: str, tag: str) -> Optional[str]:
        match = re.search(rf"<{tag}\b[^>]*>(.*?)</{tag}>", html, flags=re.IGNORECASE | re.DOTALL)
        return Tools._clean(match.group(1)) if match else None

    @staticmethod
    def _extract_meta(html: str, name: str) -> Optional[str]:
        patterns = (
            rf'<meta\b[^>]*(?:name|property)=["\']{re.escape(name)}["\'][^>]*content=["\']([^"\']+)["\'][^>]*>',
            rf'<meta\b[^>]*content=["\']([^"\']+)["\'][^>]*(?:name|property)=["\']{re.escape(name)}["\'][^>]*>',
        )
        for pattern in patterns:
            match = re.search(pattern, html, flags=re.IGNORECASE | re.DOTALL)
            if match:
                return Tools._clean(match.group(1))
        return None

    @staticmethod
    def _extract_link(html: str, rel: str) -> Optional[str]:
        match = re.search(
            rf'<link\b[^>]*rel=["\']{re.escape(rel)}["\'][^>]*href=["\']([^"\']+)["\'][^>]*>',
            html,
            flags=re.IGNORECASE | re.DOTALL,
        )
        return Tools._clean(match.group(1)) if match else None

    @staticmethod
    def _text_preview(html: str) -> str:
        without_scripts = re.sub(r"<(script|style|noscript)\b[^>]*>.*?</\1>", " ", html, flags=re.IGNORECASE | re.DOTALL)
        text = re.sub(r"<[^>]+>", " ", without_scripts)
        return Tools._clean(text)[:900]

    @staticmethod
    def _clean(value: str) -> str:
        return re.sub(r"\s+", " ", unescape(value)).strip()
