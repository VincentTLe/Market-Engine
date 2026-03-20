from __future__ import annotations

import re
from datetime import datetime
from email.utils import parsedate_to_datetime
from html import unescape
from typing import Self
from xml.etree import ElementTree

import httpx

from app.ingest.rss.types import RssFeedEntry, RssSourceDefinition

DEFAULT_TIMEOUT_SECONDS = 20.0
DEFAULT_USER_AGENT = "market-scenario-engine/0.1"
ATOM_NAMESPACE = {"atom": "http://www.w3.org/2005/Atom"}
CONTENT_NAMESPACE = {"content": "http://purl.org/rss/1.0/modules/content/"}
HTML_TAG_PATTERN = re.compile(r"<[^>]+>")


def _strip_html(value: str | None) -> str | None:
    if value is None or value == "":
        return None
    text = HTML_TAG_PATTERN.sub(" ", value)
    normalized = " ".join(unescape(text).split())
    return normalized or None


def _parse_datetime(value: str | None) -> datetime | None:
    if value is None or value == "":
        return None
    try:
        return parsedate_to_datetime(value)
    except (TypeError, ValueError):
        normalized = value.replace("Z", "+00:00")
        try:
            return datetime.fromisoformat(normalized)
        except ValueError as exc:
            raise ValueError(f"Invalid feed timestamp: {value!r}") from exc


def _child_text(
    element: ElementTree.Element,
    *paths: tuple[str, dict[str, str] | None],
) -> str | None:
    for path, namespace in paths:
        child = element.find(path, namespace)
        if child is not None and child.text:
            return child.text.strip()
    return None


def _entry_link(element: ElementTree.Element) -> str | None:
    for path, namespace in (("link", None), ("atom:link", ATOM_NAMESPACE)):
        child = element.find(path, namespace)
        if child is None:
            continue
        href = child.attrib.get("href")
        if href:
            return href.strip()
        if child.text:
            return child.text.strip()
    return None


def _parse_rss_item(item: ElementTree.Element) -> RssFeedEntry:
    title = _child_text(item, ("title", None))
    url = _child_text(item, ("link", None))
    if title is None or url is None:
        raise ValueError("RSS item must include title and link")

    return RssFeedEntry(
        entry_id=_child_text(item, ("guid", None)) or url,
        title=title,
        url=url,
        summary=_strip_html(_child_text(item, ("description", None))),
        content=_strip_html(
            _child_text(item, ("content:encoded", CONTENT_NAMESPACE))
        ),
        published_at=_parse_datetime(_child_text(item, ("pubDate", None))),
        raw_payload={
            "guid": _child_text(item, ("guid", None)),
            "pub_date": _child_text(item, ("pubDate", None)),
        },
    )


def _parse_atom_entry(entry: ElementTree.Element) -> RssFeedEntry:
    title = _child_text(entry, ("atom:title", ATOM_NAMESPACE))
    url = _entry_link(entry)
    if title is None or url is None:
        raise ValueError("Atom entry must include title and link")

    return RssFeedEntry(
        entry_id=_child_text(entry, ("atom:id", ATOM_NAMESPACE)) or url,
        title=title,
        url=url,
        summary=_strip_html(_child_text(entry, ("atom:summary", ATOM_NAMESPACE))),
        content=_strip_html(_child_text(entry, ("atom:content", ATOM_NAMESPACE))),
        published_at=_parse_datetime(
            _child_text(
                entry,
                ("atom:updated", ATOM_NAMESPACE),
                ("atom:published", ATOM_NAMESPACE),
            )
        ),
        raw_payload={
            "id": _child_text(entry, ("atom:id", ATOM_NAMESPACE)),
            "updated": _child_text(entry, ("atom:updated", ATOM_NAMESPACE)),
        },
    )


def parse_feed(xml_text: str) -> list[RssFeedEntry]:
    root = ElementTree.fromstring(xml_text)
    if root.tag.endswith("rss"):
        return [_parse_rss_item(item) for item in root.findall("./channel/item")]
    if root.tag.endswith("feed"):
        return [_parse_atom_entry(entry) for entry in root.findall("atom:entry", ATOM_NAMESPACE)]
    raise ValueError(f"Unsupported feed root tag: {root.tag}")


class RssFeedClient:
    def __init__(self, *, http_client: httpx.AsyncClient | None = None) -> None:
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            headers={
                "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml",
                "User-Agent": DEFAULT_USER_AGENT,
            },
            follow_redirects=True,
            timeout=DEFAULT_TIMEOUT_SECONDS,
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_args: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def fetch_entries(
        self,
        source: RssSourceDefinition,
        *,
        limit: int,
    ) -> list[RssFeedEntry]:
        response = await self._client.get(source.feed_url, follow_redirects=True)
        response.raise_for_status()
        entries = parse_feed(response.text)
        return entries[:limit]
