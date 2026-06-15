"""混合 RAG 引擎 — 向量检索 + BM25 + RRF 重排序 + Cross-Encoder"""
from __future__ import annotations
import os
import hashlib
import json
import pickle
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional
from collections import defaultdict

from rank_bm25 import BM25Okapi
import numpy as np
import structlog

logger = structlog.get_logger()


@dataclass
class RetrievalResult:
    content: str
    source: str
    score: float
    metadata: dict = field(default_factory=dict)


@dataclass
class RerankedResult:
    content: str
    source: str
    semantic_score: float
    bm25_score: float
    rrf_score: float
    rerank_score: float
    metadata: dict = field(default_factory=dict)


class HybridRAGEngine:
    """混合 RAG 检索引擎"""

    def __init__(self):
        from src.config import settings
        self.settings = settings
        self._vector_stores: dict = {}  # P1-4: 多 collection 支持
        self._bm25_index = None
        self._documents = []
        self._doc_hashes = set()
        self._reranker = None

    # Agent → Collection 映射（P1-4 多 collection 支持）
    AGENT_COLLECTION_MAP = {
        "architect": "tech_docs",
        "general": "tech_docs",
    }

    def _init_vector_store(self, collection_name: str = "tech_docs"):
        """初始化向量存储（支持多 collection）"""
        cache_key = collection_name
        if cache_key not in self._vector_stores:
            from langchain_openai import OpenAIEmbeddings
            from langchain_community.vectorstores import Chroma

            embeddings = OpenAIEmbeddings(
                model=self.settings.EMBEDDING_MODEL,
                openai_api_key=self.settings.EMBEDDING_API_KEY or self.settings.OPENAI_API_KEY,
                openai_api_base=self.settings.EMBEDDING_BASE_URL or self.settings.OPENAI_BASE_URL or None,
                dimensions=self.settings.EMBEDDING_DIMENSIONS,
            )

            self._vector_stores[cache_key] = Chroma(
                collection_name=collection_name,
                embedding_function=embeddings,
                persist_directory=self.settings.CHROMA_DIR,
            )
        return self._vector_stores[cache_key]

    def _init_bm25(self, documents: list[str]):
        """初始化 BM25 索引"""
        tokenized_docs = [doc.lower().split() for doc in documents]
        self._bm25_index = BM25Okapi(tokenized_docs)

    def _init_reranker(self):
        """初始化 Cross-Encoder 重排序器"""
        if self._reranker is None:
            try:
                from sentence_transformers import CrossEncoder
                self._reranker = CrossEncoder(
                    self.settings.RERANKER_MODEL,
                    max_length=512,
                )
            except Exception as e:
                logger.warning("重排序器初始化失败，使用无重排模式", error=str(e))
                self._reranker = None
        return self._reranker

    async def retrieve(
        self,
        query: str,
        agent_type: str = "general",
        top_k: int = 10,
        rerank_top_n: int = 4,
    ) -> list[RerankedResult]:
        """混合检索：向量 + BM25 + RRF + Cross-Encoder 重排序
        
        容错设计：任何检索步骤失败时返回空列表，不影响 Agent 主流程。
        """
        try:
            # 1. 向量检索
            try:
                vector_results = await self._vector_search(query, agent_type, top_k)
            except Exception as e:
                logger.debug("向量检索跳过", error=str(e))
                vector_results = []

            # 2. BM25 检索
            try:
                bm25_results = self._bm25_search(query, top_k)
            except Exception as e:
                logger.debug("BM25 检索跳过", error=str(e))
                bm25_results = []

            # 如果两种检索都失败，直接返回空
            if not vector_results and not bm25_results:
                return []

            # 3. RRF 融合
            rrf_results = self._rrf_fusion(vector_results, bm25_results, k=60)

            # 4. Cross-Encoder 重排序
            try:
                reranked = self._rerank(query, rrf_results, rerank_top_n)
            except Exception as e:
                logger.debug("重排序跳过", error=str(e))
                reranked = rrf_results[:rerank_top_n]

            return reranked
        except Exception as e:
            logger.warning("RAG 检索整体失败，返回空结果", error=str(e))
            return []

    async def _vector_search(self, query: str, agent_type: str, top_k: int) -> list[RetrievalResult]:
        """向量检索（按 agent_type 路由到对应 collection）"""
        collection = self.AGENT_COLLECTION_MAP.get(agent_type, "tech_docs")
        store = self._init_vector_store(collection)
        docs = store.similarity_search_with_score(query, k=top_k)

        results = []
        for doc, score in docs:
            results.append(RetrievalResult(
                content=doc.page_content,
                source=doc.metadata.get("source", ""),
                score=1 - score,
                metadata=doc.metadata,
            ))
        return results

    def _ensure_bm25(self):
        """懒加载 BM25 索引：从向量库同步文档"""
        if self._bm25_index is not None:
            return
        try:
            store = self._init_vector_store()
            # 从 ChromaDB 获取所有文档
            collection = store._collection
            if collection and collection.count() > 0:
                result = collection.get(include=["documents"])
                self._documents = result.get("documents", [])
                if self._documents:
                    self._init_bm25(self._documents)
                    logger.info("BM25 索引初始化完成", docs=len(self._documents))
        except Exception as e:
            logger.warning("BM25 索引初始化失败", error=str(e))

    def _bm25_search(self, query: str, top_k: int) -> list[RetrievalResult]:
        """BM25 检索"""
        self._ensure_bm25()
        if self._bm25_index is None:
            return []

        tokenized_query = query.lower().split()
        scores = self._bm25_index.get_scores(tokenized_query)

        top_indices = np.argsort(scores)[::-1][:top_k]
        results = []
        for idx in top_indices:
            if idx < len(self._documents):
                results.append(RetrievalResult(
                    content=self._documents[idx],
                    source="bm25",
                    score=float(scores[idx]),
                ))
        return results

    def _rrf_fusion(
        self,
        vector_results: list[RetrievalResult],
        bm25_results: list[RetrievalResult],
        k: int = 60,
    ) -> list[RetrievalResult]:
        """RRF (Reciprocal Rank Fusion) 融合"""
        rrf_scores = defaultdict(float)
        content_map = {}

        for rank, result in enumerate(vector_results):
            key = self._hash_content(result.content)
            rrf_scores[key] += 1.0 / (k + rank + 1)
            content_map[key] = result

        for rank, result in enumerate(bm25_results):
            key = self._hash_content(result.content)
            rrf_scores[key] += 1.0 / (k + rank + 1)
            if key not in content_map:
                content_map[key] = result

        sorted_keys = sorted(rrf_scores.keys(), key=lambda x: rrf_scores[x], reverse=True)
        results = []
        for key in sorted_keys:
            result = content_map[key]
            result.score = rrf_scores[key]
            results.append(result)

        return results

    def _rerank(self, query: str, results: list[RetrievalResult], top_n: int) -> list[RerankedResult]:
        """Cross-Encoder 重排序"""
        reranker = self._init_reranker()

        if reranker is None or not results:
            # 降级：直接返回
            return [
                RerankedResult(
                    content=r.content,
                    source=r.source,
                    semantic_score=r.score,
                    bm25_score=0.0,
                    rrf_score=r.score,
                    rerank_score=r.score,
                    metadata=r.metadata,
                )
                for r in results[:top_n]
            ]

        pairs = [(query, r.content) for r in results]
        scores = reranker.predict(pairs)

        for i, score in enumerate(scores):
            results[i].score = float(score)

        results.sort(key=lambda x: x.score, reverse=True)

        return [
            RerankedResult(
                content=r.content,
                source=r.source,
                semantic_score=r.score,
                bm25_score=0.0,
                rrf_score=r.score,
                rerank_score=r.score,
                metadata=r.metadata,
            )
            for r in results[:top_n]
        ]

    def _hash_content(self, content: str) -> str:
        return hashlib.md5(content[:500].encode()).hexdigest()


# 全局单例
rag_engine = HybridRAGEngine()
