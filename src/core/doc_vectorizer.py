"""用户上传文档的向量化 — 切分 + embedding + 存入 ChromaDB"""
from __future__ import annotations

import structlog

logger = structlog.get_logger()

# 用户文档专用 collection 名称
USER_DOCS_COLLECTION = "user_docs"


def vectorize_document(project_id: str, filename: str, text: str) -> int:
    """
    将文档文本切分并向量存入 ChromaDB 的 user_docs collection。

    Args:
        project_id: 项目 ID（作为 metadata，支持按项目过滤检索）
        filename: 原始文件名
        text: 解析后的完整文本

    Returns:
        创建的 chunk 数量
    """
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    from langchain_core.documents import Document
    from langchain_openai import OpenAIEmbeddings
    from langchain_community.vectorstores import Chroma
    from src.config import settings

    if not text or not text.strip():
        return 0

    # 切分文档
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.RAG_CHUNK_SIZE,
        chunk_overlap=settings.RAG_CHUNK_OVERLAP,
        separators=["\n## ", "\n### ", "\n\n", "\n", "。", ". ", " ", ""],
    )

    chunks_text = splitter.split_text(text)

    # 构建 Document 对象（带 metadata）
    documents = []
    for i, chunk in enumerate(chunks_text):
        documents.append(Document(
            page_content=chunk,
            metadata={
                "project_id": project_id,
                "source": filename,
                "chunk_index": i,
                "doc_type": "user_upload",
            },
        ))

    if not documents:
        return 0

    # 向量化并存入 ChromaDB
    embeddings = OpenAIEmbeddings(
        model=settings.EMBEDDING_MODEL,
        openai_api_key=settings.EMBEDDING_API_KEY or settings.OPENAI_API_KEY,
        openai_api_base=settings.EMBEDDING_BASE_URL or settings.OPENAI_BASE_URL or None,
        dimensions=settings.EMBEDDING_DIMENSIONS,
    )

    Chroma.from_documents(
        documents=documents,
        embedding=embeddings,
        collection_name=USER_DOCS_COLLECTION,
        persist_directory=settings.CHROMA_DIR,
    )

    logger.info("文档已向量化", project_id=project_id, filename=filename, chunks=len(documents))
    return len(documents)


def search_user_docs(query: str, project_id: str = "", top_k: int = 5) -> list[dict]:
    """
    在用户上传的文档中检索相关内容。

    Args:
        query: 检索查询
        project_id: 可选，限定在某个项目的文档中检索
        top_k: 返回结果数

    Returns:
        [{"content": str, "source": str, "score": float}, ...]
    """
    from langchain_openai import OpenAIEmbeddings
    from langchain_community.vectorstores import Chroma
    from src.config import settings

    embeddings = OpenAIEmbeddings(
        model=settings.EMBEDDING_MODEL,
        openai_api_key=settings.EMBEDDING_API_KEY or settings.OPENAI_API_KEY,
        openai_api_base=settings.EMBEDDING_BASE_URL or settings.OPENAI_BASE_URL or None,
        dimensions=settings.EMBEDDING_DIMENSIONS,
    )

    store = Chroma(
        collection_name=USER_DOCS_COLLECTION,
        embedding_function=embeddings,
        persist_directory=settings.CHROMA_DIR,
    )

    # 构建过滤条件
    filter_dict = {"project_id": project_id} if project_id else None

    try:
        results = store.similarity_search_with_relevance_scores(
            query, k=top_k, filter=filter_dict
        )
    except Exception:
        # collection 为空或不存在时返回空
        return []

    formatted = []
    for doc, score in results:
        formatted.append({
            "content": doc.page_content,
            "source": doc.metadata.get("source", "unknown"),
            "score": round(score, 4),
            "project_id": doc.metadata.get("project_id", ""),
        })

    return formatted
