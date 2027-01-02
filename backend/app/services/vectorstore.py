"""
Vector store service wrapping Supabase.

Provides document storage, **hybrid retrieval** (BM25 keyword search +
dense semantic search fused via Reciprocal Rank Fusion), and collection
statistics for the recipe knowledge base.
"""

from __future__ import annotations

import json
import logging
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from rank_bm25 import BM25Okapi
from supabase.client import Client, create_client, ClientOptions

from app.config import settings
from app.ingredients import food_words

logger = logging.getLogger(__name__)

TABLE_NAME = "documents"
QUERY_NAME = "match_documents"
EMBEDDING_SIZE = 1536  # must match the column in supabase_schema.sql

# Used when Supabase is unreachable or empty, so retrieval still works.
LOCAL_RECIPES = Path(__file__).resolve().parents[2] / "data" / "recipes_tagged.json"

_PAGE_SIZE = 1000
# Metadata filters run in Python, so fetch enough candidates to filter from.
_FILTERED_MATCH_COUNT = 200

# Default constant for Reciprocal Rank Fusion (RRF)
_RRF_K = 60


def _docs_match_filter(doc: Document, filters: dict | None) -> bool:
    """Check if a document's metadata satisfies a metadata filter."""
    if filters is None:
        return True

    meta = doc.metadata or {}

    if "$and" in filters:
        return all(_docs_match_filter(doc, sub) for sub in filters["$and"])

    for key, condition in filters.items():
        if key.startswith("$"):
            continue
        meta_val = meta.get(key)
        if isinstance(condition, dict):
            # e.g. {"$eq": "vegetarian"}
            if "$eq" in condition and meta_val != condition["$eq"]:
                return False
            if "$in" in condition and meta_val not in condition["$in"]:
                return False
        else:
            # Plain equality
            if meta_val != condition:
                return False

    return True


class KeywordRetriever(BaseRetriever):
    """Ranks every document by how well its words match the query (BM25)."""

    documents: list[Document]
    index: BM25Okapi

    @classmethod
    def from_documents(cls, documents: list[Document]) -> KeywordRetriever:
        index = BM25Okapi([food_words(d.page_content) for d in documents])
        return cls(documents=documents, index=index)

    def _get_relevant_documents(self, query: str, **kwargs) -> list[Document]:
        return self.index.get_top_n(food_words(query), self.documents, n=len(self.documents))


class HybridRetriever(BaseRetriever):
    """Custom hybrid retriever combining BM25 + semantic search via RRF."""

    bm25_retriever: KeywordRetriever
    semantic_retriever: Any  # VectorStoreRetriever
    bm25_weight: float = 0.5
    semantic_weight: float = 0.5
    top_k: int = 5
    metadata_filter: dict | None = None

    def _get_relevant_documents(self, query: str, **kwargs) -> list[Document]:
        """Retrieve and fuse results from BM25 and semantic retrievers."""
        # BM25 ranks the whole corpus; filter before truncating so a narrow
        # filter still returns its best matches.
        bm25_docs = [
            d for d in self.bm25_retriever.invoke(query)
            if _docs_match_filter(d, self.metadata_filter)
        ][: self.top_k]

        semantic_docs: list[Document] = []
        if self.semantic_retriever is not None:
            try:
                semantic_docs = self.semantic_retriever.invoke(query)
            except Exception as exc:
                logger.warning("Semantic search failed, using BM25 only: %s", exc)

        return self._reciprocal_rank_fusion(
            ranked_lists=[
                (bm25_docs, self.bm25_weight),
                (semantic_docs, self.semantic_weight),
            ],
            top_k=self.top_k,
        )

    @staticmethod
    def _reciprocal_rank_fusion(
        ranked_lists: list[tuple[list[Document], float]],
        top_k: int,
        k: int = _RRF_K,
    ) -> list[Document]:
        scores: dict[str, float] = defaultdict(float)
        doc_map: dict[str, Document] = {}

        for docs, weight in ranked_lists:
            for rank, doc in enumerate(docs, start=1):
                doc_key = doc.page_content
                scores[doc_key] += weight / (k + rank)
                if doc_key not in doc_map:
                    doc_map[doc_key] = doc

        sorted_keys = sorted(scores, key=lambda key: scores[key], reverse=True)
        return [doc_map[key] for key in sorted_keys[:top_k]]


class VectorStoreService:
    """Manages a persistent Supabase-backed vector store with hybrid retrieval."""

    def __init__(self) -> None:
        self.supabase_url = settings.SUPABASE_URL
        self.supabase_key = settings.SUPABASE_KEY

        self._embeddings = GoogleGenerativeAIEmbeddings(
            model=settings.GEMINI_EMBEDDING_MODEL,
            google_api_key=settings.GOOGLE_API_KEY or "not-set",
            output_dimensionality=EMBEDDING_SIZE,
        )

        # Fallback to avoid crashing locally if keys aren't set yet
        if not self.supabase_url or not self.supabase_key:
            logger.warning("Supabase URL or Key missing! Vector operations will fail.")
            self.supabase: Client | None = None
        else:
            self.supabase = create_client(
                self.supabase_url, 
                self.supabase_key,
                options=ClientOptions(postgrest_client_timeout=120)
            )

        self._source = "Supabase Cloud"
        self._all_documents: list[Document] = self._load_all_documents()
        self._bm25_retriever: KeywordRetriever | None = None

        logger.info(
            "VectorStoreService initialised — loaded %d documents from %s",
            len(self._all_documents),
            self._source,
        )

    def _load_all_documents(self) -> list[Document]:
        """Load the corpus from Supabase, or the local file if that fails."""
        if self.supabase:
            try:
                docs = self._load_supabase_documents()
                if docs:
                    return docs
                logger.warning("Supabase has no recipes; using the local file.")
            except Exception as exc:
                logger.error("Supabase unreachable; using the local file: %s", exc)

        # Imported here because the ingestion module imports this one.
        from app.services.ingestion import recipes_to_documents

        self._source = "Local file (Supabase unavailable or empty)"
        try:
            return recipes_to_documents(
                json.loads(LOCAL_RECIPES.read_text(encoding="utf-8"))
            )
        except (OSError, ValueError) as exc:
            logger.error("Could not load %s: %s", LOCAL_RECIPES, exc)
            return []

    def _load_supabase_documents(self) -> list[Document]:
        # PostgREST caps each response, so read page by page.
        docs: list[Document] = []
        while True:
            rows = (
                self.supabase.table(TABLE_NAME)
                .select("content, metadata")
                .order("id")
                .range(len(docs), len(docs) + _PAGE_SIZE - 1)
                .execute()
                .data
            )
            if not rows:
                return docs
            docs.extend(
                Document(page_content=row["content"], metadata=row["metadata"] or {})
                for row in rows
            )

    def _rebuild_bm25(self) -> None:
        if self._all_documents:
            self._bm25_retriever = KeywordRetriever.from_documents(self._all_documents)
        else:
            self._bm25_retriever = None

    def _get_bm25_retriever(self) -> KeywordRetriever | None:
        """Return a BM25 retriever that ranks the whole corpus."""
        if self._bm25_retriever is None:
            self._rebuild_bm25()
        return self._bm25_retriever

    def get_retriever(self, k: int = 5, filters: dict[str, Any] | None = None):
        if not self.supabase:
            raise ValueError("Vector store not initialized. Check Supabase keys.")
            
        class DirectSupabaseRetriever(BaseRetriever):
            supabase: Any
            k: int
            filters: dict | None
            embeddings: Any
            
            def _get_relevant_documents(self, query: str, **kwargs) -> list[Document]:
                query_embedding = self.embeddings.embed_query(query)
                res = self.supabase.rpc(
                    QUERY_NAME,
                    {
                        "query_embedding": query_embedding,
                        "match_count": _FILTERED_MATCH_COUNT if self.filters else self.k,
                        "filter": {},
                    }
                ).execute()
                
                docs = []
                for row in res.data:
                    docs.append(Document(page_content=row["content"], metadata=row["metadata"] or {}))
                return [d for d in docs if _docs_match_filter(d, self.filters)][: self.k]

        return DirectSupabaseRetriever(
            supabase=self.supabase, 
            k=k, 
            filters=filters, 
            embeddings=self._embeddings
        )

    def get_hybrid_retriever(
        self,
        k: int = 5,
        filters: dict[str, Any] | None = None,
        *,
        semantic_weight: float = 0.5,
        bm25_weight: float = 0.5,
    ) -> HybridRetriever | Any:
        
        semantic = self.get_retriever(k=k, filters=filters) if self.supabase else None
        bm25 = self._get_bm25_retriever()

        if bm25 is None:
            if semantic is None:
                raise ValueError("No recipes available. Check Supabase keys.")
            return semantic

        hybrid = HybridRetriever(
            bm25_retriever=bm25,
            semantic_retriever=semantic,
            bm25_weight=bm25_weight,
            semantic_weight=semantic_weight,
            top_k=k,
            metadata_filter=filters,
        )
        return hybrid

    def add_documents(self, documents: list[Document]) -> None:
        if not documents:
            return
        if not self.supabase:
            raise ValueError("Vector store not initialized. Check Supabase keys.")

        # Content-based ids make re-ingesting a file an update, not a duplicate.
        unique = {d.page_content: d for d in documents}
        vectors = self._embeddings.embed_documents(list(unique))
        rows = [
            {
                "id": str(uuid.uuid5(uuid.NAMESPACE_URL, text)),
                "content": text,
                "metadata": doc.metadata,
                "embedding": vector,
            }
            for (text, doc), vector in zip(unique.items(), vectors, strict=True)
        ]
        if not self.supabase.table(TABLE_NAME).upsert(rows).execute().data:
            raise RuntimeError("Supabase saved no recipes.")
        kept = [d for d in self._all_documents if d.page_content not in unique]
        self._all_documents = kept + list(unique.values())
        self._bm25_retriever = None

    def get_collection_stats(self) -> dict[str, Any]:
        count = len(self._all_documents)
        return {
            "collection_name": TABLE_NAME,
            "document_count": count,
            "bm25_document_count": count,
            "persist_directory": self._source,
        }


_instance: VectorStoreService | None = None

def get_vectorstore_service() -> VectorStoreService:
    global _instance
    if _instance is None:
        _instance = VectorStoreService()
    return _instance
