import logging

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.config import settings
from app.services.embeddings import embed_texts

logger = logging.getLogger(__name__)

COLLECTION_NAME = "bhel_documents"


class VectorStore:
    def __init__(self) -> None:
        self._client = chromadb.PersistentClient(
            path=str(settings.chroma_dir),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self._collection = self._client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
        logger.info(
            "ChromaDB ready at %s | documents=%d chunks=%d",
            settings.chroma_dir,
            self.count_documents(),
            self.count_total_chunks(),
        )

    def add_chunks(
        self,
        document_id: str,
        chunks: list[dict],
        metadata_base: dict,
    ) -> int:
        if not chunks:
            return 0

        ids: list[str] = []
        documents: list[str] = []
        metadatas: list[dict] = []

        for i, chunk in enumerate(chunks):
            chunk_id = f"{document_id}_{i}"
            ids.append(chunk_id)
            documents.append(chunk["text"])
            meta = {
                **metadata_base,
                "document_id": document_id,
                "chunk_index": i,
                "section": str(chunk.get("section", "Document"))[:200],
                "is_reference": "true" if chunk.get("is_reference") else "false",
                "char_start": int(chunk.get("char_start", 0)),
                "char_end": int(chunk.get("char_end", 0)),
            }
            if chunk.get("page") is not None:
                meta["page"] = int(chunk["page"])
            metadatas.append(meta)

        logger.info(
            "Generating embeddings for %d chunk(s) (document=%s)…",
            len(documents),
            document_id,
        )
        embeddings = embed_texts(documents)
        logger.info("Embedding generation complete — indexing into ChromaDB…")

        self._collection.add(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )
        logger.info("ChromaDB add complete: %d chunk(s) stored under document %s", len(chunks), document_id)
        return len(chunks)

    def delete_document(self, document_id: str) -> None:
        existing = self._collection.get(where={"document_id": document_id})
        if existing["ids"]:
            self._collection.delete(ids=existing["ids"])
            logger.info("Removed %d vector(s) for document %s", len(existing["ids"]), document_id)

    def search(
        self,
        query: str,
        top_k: int,
        document_ids: list[str] | None = None,
        category: str | None = None,
        fetch_multiplier: int = 3,
    ) -> list[dict]:
        candidate_k = min(max(top_k * fetch_multiplier, top_k), 50)
        query_embedding = embed_texts([query])[0]
        where_filter: dict | None = None

        if document_ids and category:
            where_filter = {
                "$and": [
                    {"document_id": {"$in": document_ids}},
                    {"category": category},
                ]
            }
        elif document_ids:
            where_filter = {"document_id": {"$in": document_ids}}
        elif category:
            where_filter = {"category": category}

        logger.info(
            "ChromaDB semantic search: query=%r top_k=%d (fetching %d candidates)",
            query[:80],
            top_k,
            candidate_k,
        )

        results = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=candidate_k,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

        hits: list[dict] = []
        if not results["ids"] or not results["ids"][0]:
            logger.info("ChromaDB returned 0 results")
            return hits

        for i, chunk_id in enumerate(results["ids"][0]):
            distance = results["distances"][0][i] if results["distances"] else 1.0
            relevance = max(0.0, 1.0 - distance)
            meta = results["metadatas"][0][i] if results["metadatas"] else {}
            hits.append(
                {
                    "id": chunk_id,
                    "text": results["documents"][0][i],
                    "metadata": meta,
                    "relevance_score": round(relevance, 4),
                    "vector_score": round(relevance, 4),
                }
            )

        logger.info("ChromaDB returned %d candidate chunk(s)", len(hits))
        return hits

    def count_documents(self) -> int:
        all_meta = self._collection.get(include=["metadatas"])
        doc_ids = set()
        for meta in all_meta.get("metadatas") or []:
            if meta and "document_id" in meta:
                doc_ids.add(meta["document_id"])
        return len(doc_ids)

    def count_total_chunks(self) -> int:
        return self._collection.count()


_vector_store: VectorStore | None = None


def get_vector_store() -> VectorStore:
    global _vector_store
    if _vector_store is None:
        _vector_store = VectorStore()
    return _vector_store
