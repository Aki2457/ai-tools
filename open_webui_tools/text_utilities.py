"""
title: Text Utilities
author: ai-tools contributors
git_url: https://github.com/wheelofduri/ai-tools
description: Provides local text statistics, URL-safe slugs, and SHA-256 hashes.
required_open_webui_version: 0.4.0
requirements: pydantic
version: 1.0.0
licence: MIT
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import Counter

from pydantic import BaseModel, Field


class Tools:
    """Small deterministic utilities that do not transmit supplied text to another service."""

    class Valves(BaseModel):
        maximum_text_characters: int = Field(
            default=100_000, ge=1000, le=1_000_000, description="Maximum text size accepted by a utility call."
        )
        top_word_count: int = Field(default=12, ge=3, le=30, description="Maximum frequent words in analysis output.")

    def __init__(self) -> None:
        self.valves = self.Valves()

    async def analyze_text(self, text: str) -> str:
        """
        Calculates deterministic text statistics and common non-trivial words locally.

        :param text: Text to analyze. Content stays in the tool process.
        :return: Markdown table with character, word, line, sentence, paragraph, and frequent-word statistics.
        """
        error = self._validate_length(text)
        if error:
            return error
        normalized = text.strip()
        if not normalized:
            return "Please provide non-empty text."
        words = re.findall(r"[\w']+", normalized.lower(), flags=re.UNICODE)
        sentences = [item for item in re.split(r"(?<=[.!?])\s+", normalized) if item.strip()]
        paragraphs = [item for item in re.split(r"\n\s*\n", normalized) if item.strip()]
        long_words = [word for word in words if len(word) > 2 and not word.isdigit()]
        common = Counter(long_words).most_common(self.valves.top_word_count)
        avg_word_length = sum(len(word) for word in words) / len(words) if words else 0
        lines = [
            "## Text analysis",
            "",
            "| Measure | Value |",
            "| --- | ---: |",
            f"| Characters (including spaces) | {len(text):,} |",
            f"| Characters (without whitespace) | {len(re.sub(r'\\s+', '', text)):,} |",
            f"| Words | {len(words):,} |",
            f"| Lines | {len(text.splitlines()):,} |",
            f"| Paragraphs | {len(paragraphs):,} |",
            f"| Approximate sentences | {len(sentences):,} |",
            f"| Average word length | {avg_word_length:.2f} |",
            "",
            "**Most frequent non-trivial words:**",
            ", ".join(f"`{word}` ({count})" for word, count in common) or "No words longer than two characters.",
        ]
        return "\n".join(lines)

    async def make_slug(self, text: str, separator: str = "-") -> str:
        """
        Converts text to a lowercase URL-safe slug without using an external service.

        :param text: Heading, title, or phrase to convert.
        :param separator: One-character separator, usually "-" or "_".
        :return: The URL-safe slug in a Markdown code block.
        """
        error = self._validate_length(text)
        if error:
            return error
        if separator not in {"-", "_"}:
            return "`separator` must be `-` or `_`."
        ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
        slug = re.sub(r"[^a-z0-9]+", separator, ascii_text.lower()).strip(separator)
        return f"## URL-safe slug\n\n```text\n{slug or '(empty slug)'}\n```"

    async def hash_text(self, text: str) -> str:
        """
        Calculates a SHA-256 checksum of supplied text locally.

        :param text: Text whose exact UTF-8 byte representation should be hashed.
        :return: SHA-256 digest in hexadecimal form.
        """
        error = self._validate_length(text)
        if error:
            return error
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        return f"## SHA-256\n\n```text\n{digest}\n```\n\nThe digest was calculated from the exact UTF-8 text supplied to the tool."

    def _validate_length(self, text: str) -> str:
        if len(text) > self.valves.maximum_text_characters:
            return f"Text exceeds the configured {self.valves.maximum_text_characters:,}-character limit."
        return ""
