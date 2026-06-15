"""知识库路由 — /api/v2/knowledge"""
import os

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_session
from src.core.auth import get_current_user
from src.repositories.audit_repo import AuditLogRepository
from src.schemas.knowledge import KnowledgeDocument, KnowledgeSearchRequest

router = APIRouter(prefix="/api/v2/knowledge", tags=["知识库"])


@router.get("/collections")
async def list_collections(user: dict = Depends(get_current_user)):
    from src.core.ingest import COLLECTIONS
    collections = []
    for name, source_dir in COLLECTIONS.items():
        doc_count = len([f for f in os.listdir(source_dir) if f.endswith((".md", ".txt"))]) if os.path.exists(source_dir) else 0
        collections.append({"name": name, "source_dir": source_dir, "document_count": doc_count})
    return {"collections": collections}


@router.post("/{collection}/documents")
async def add_document(
    collection: str,
    doc: KnowledgeDocument,
    request: Request,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    from src.core.ingest import COLLECTIONS, IncrementalIngester

    if collection not in COLLECTIONS:
        raise HTTPException(status_code=404, detail=f"Collection '{collection}' 不存在")

    source_dir = COLLECTIONS[collection]
    os.makedirs(source_dir, exist_ok=True)

    filename = f"{doc.source.replace('/', '_').replace(' ', '_')}.md"
    filepath = os.path.join(source_dir, filename)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(doc.content)

    ingester = IncrementalIngester()
    stats = ingester.ingest_collection(collection, source_dir)

    audit_repo = AuditLogRepository(session)
    await audit_repo.log(
        user["user_id"], "knowledge_add", f"/api/v2/knowledge/{collection}/documents",
        details={"filename": filename, "chunks": stats.chunks_created},
        ip=request.client.host,
    )

    return {
        "status": "ok",
        "collection": collection,
        "filename": filename,
        "chunks_created": stats.chunks_created,
    }


@router.delete("/{collection}/documents/{filename}")
async def delete_document(
    collection: str,
    filename: str,
    request: Request,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    from src.core.ingest import COLLECTIONS, IncrementalIngester

    if collection not in COLLECTIONS:
        raise HTTPException(status_code=404, detail=f"Collection '{collection}' 不存在")

    source_dir = COLLECTIONS[collection]
    filepath = os.path.join(source_dir, filename)

    if not os.path.exists(filepath):
        raise HTTPException(status_code=404, detail="文档不存在")

    os.remove(filepath)

    ingester = IncrementalIngester()
    stats = ingester.ingest_collection(collection, source_dir)

    audit_repo = AuditLogRepository(session)
    await audit_repo.log(
        user["user_id"], "knowledge_delete", f"/api/v2/knowledge/{collection}/documents/{filename}",
        details={"filename": filename},
        ip=request.client.host,
    )

    return {"status": "ok", "collection": collection, "deleted": filename}


@router.post("/search")
async def search_knowledge(
    req: KnowledgeSearchRequest,
    user: dict = Depends(get_current_user),
):
    from src.core.rag_engine import rag_engine

    results = await rag_engine.retrieve(
        query=req.query,
        agent_type="general",
        top_k=req.top_k,
    )

    return {
        "query": req.query,
        "collection": req.collection,
        "results": [
            {"content": r.content[:500], "source": r.source, "score": round(r.score, 4)}
            for r in results
        ],
    }


@router.post("/reindex")
async def reindex_knowledge(
    request: Request,
    user: dict = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    from src.core.ingest import ingest_all

    stats = ingest_all()

    audit_repo = AuditLogRepository(session)
    await audit_repo.log(
        user["user_id"], "knowledge_reindex", "/api/v2/knowledge/reindex",
        details={"collections": len(stats)},
        ip=request.client.host,
    )

    return {
        "status": "ok",
        "collections": [
            {"name": s.collection, "added": s.files_added, "updated": s.files_updated, "chunks": s.chunks_created}
            for s in stats
        ],
    }
