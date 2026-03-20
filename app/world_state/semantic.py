from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.world_state.types import EvidenceItem


def build_evidence_document(item: EvidenceItem) -> str:
    parts = [item.title]
    if item.summary:
        parts.append(item.summary)
    if item.content:
        parts.append(item.content)
    return "\n\n".join(parts)


class SemanticEvidenceIndex:
    def __init__(self, *, collection_name: str = "evidence") -> None:
        settings = get_settings()
        self.collection_name = collection_name
        self.persist_directory = Path(settings.chroma_persist_directory)
        self.persist_directory.mkdir(parents=True, exist_ok=True)

    def _collection(self) -> Any:  # pragma: no cover - thin wrapper over Chroma
        import chromadb
        from chromadb.config import Settings as ChromaSettings

        client = chromadb.PersistentClient(
            path=str(self.persist_directory),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        return client.get_or_create_collection(name=self.collection_name)

    def upsert(self, items: Sequence[EvidenceItem]) -> None:
        collection = self._collection()
        metadatas: list[dict[str, object]] = []
        for item in items:
            metadata: dict[str, object] = {
                "source": item.source,
                "authority_score": item.authority_score,
            }
            if item.published_at is not None:
                metadata["published_at"] = item.published_at.isoformat()
            if item.url is not None:
                metadata["url"] = item.url
            metadatas.append(metadata)

        collection.upsert(
            ids=[item.evidence_id for item in items],
            documents=[build_evidence_document(item) for item in items],
            metadatas=metadatas,
        )

    def query(self, query_text: str, *, limit: int = 5) -> list[str]:
        collection = self._collection()
        result = collection.query(query_texts=[query_text], n_results=limit)
        ids = result.get("ids", [[]])
        return list(ids[0])
