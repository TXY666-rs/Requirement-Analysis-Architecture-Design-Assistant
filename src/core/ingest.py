"""增量文档注入 — 变更检测 + 批量向量化 + 状态持久化"""
from __future__ import annotations
import os
import hashlib
import json
from dataclasses import dataclass

from langchain_community.document_loaders import TextLoader, DirectoryLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings
from langchain_community.vectorstores import Chroma
import structlog

logger = structlog.get_logger()

CHROMA_DIR = "./chroma_db"
CHUNK_SIZE = 800
CHUNK_OVERLAP = 100
INGEST_STATE_FILE = "./data/.ingest_state.json"

COLLECTIONS = {
    "tech_docs": "data/raw/tech_docs",
    "code_templates": "data/raw/code_templates",
    "troubleshooting": "data/raw/troubleshooting",
    "eng_standards": "data/raw/eng_standards",
}


@dataclass
class IngestStats:
    collection: str
    files_added: int
    files_updated: int
    files_removed: int
    chunks_created: int


class IncrementalIngester:
    """增量文档注入器"""

    def __init__(self, chroma_dir: str = CHROMA_DIR):
        from src.config import settings
        self.chroma_dir = chroma_dir
        self.embeddings = OpenAIEmbeddings(
            model=settings.EMBEDDING_MODEL,
            openai_api_key=settings.OPENAI_API_KEY,
            openai_api_base=settings.OPENAI_BASE_URL or None,
        )
        self.state = self._load_state()

    def _load_state(self) -> dict:
        """加载上次注入状态"""
        if os.path.exists(INGEST_STATE_FILE):
            with open(INGEST_STATE_FILE, "r") as f:
                return json.load(f)
        return {}

    def _save_state(self):
        os.makedirs(os.path.dirname(INGEST_STATE_FILE), exist_ok=True)
        with open(INGEST_STATE_FILE, "w") as f:
            json.dump(self.state, f, indent=2)

    def _hash_file(self, filepath: str) -> str:
        with open(filepath, "r", encoding="utf-8") as f:
            content = f.read()
        return hashlib.md5(content.encode()).hexdigest()

    def _scan_directory(self, source_dir: str) -> dict[str, str]:
        """扫描目录，返回 {相对路径: 哈希}"""
        files = {}
        if not os.path.exists(source_dir):
            return files
        for root, _, filenames in os.walk(source_dir):
            for fname in filenames:
                if fname.endswith((".md", ".txt")):
                    full_path = os.path.join(root, fname)
                    rel_path = os.path.relpath(full_path, source_dir)
                    files[rel_path] = self._hash_file(full_path)
        return files

    def ingest_collection(self, name: str, source_dir: str) -> IngestStats:
        """增量注入单个 collection

        ★ B15 修复：旧代码计算了 added/updated/removed，但实际加载时用
        DirectoryLoader 加载全部 .md，然后全部 chunks 写入 Chroma（from_documents 是追加），
        对旧 chunks 不删除。每 reindex 一次向量库翻倍，检索结果重复。
        现在改为：只加载 changed 集合的文件，写入前按 source 删除旧 chunks。
        """
        if not os.path.exists(source_dir):
            os.makedirs(source_dir, exist_ok=True)
            return IngestStats(name, 0, 0, 0, 0)

        current_files = self._scan_directory(source_dir)
        prev_files = self.state.get(name, {})

        added = set(current_files.keys()) - set(prev_files.keys())
        removed = set(prev_files.keys()) - set(current_files.keys())
        updated = {f for f in current_files if f in prev_files and current_files[f] != prev_files[f]}

        changed = added | updated
        if not changed and not removed:
            return IngestStats(name, len(added), len(updated), len(removed), 0)

        # ★ B15 修复：先删除 changed + removed 集合对应的旧 chunks
        # （updated 和 removed 的文件在向量库中都有旧版本，必须先清理）
        sources_to_delete = list(changed | removed)
        if sources_to_delete:
            try:
                store = Chroma(
                    collection_name=name,
                    embedding_function=self.embeddings,
                    persist_directory=self.chroma_dir,
                )
                store.delete(
                    collection_name=name,
                    filter={"source": {"$in": sources_to_delete}},
                )
                logger.info("已删除旧 chunks", name=name, count=len(sources_to_delete))
            except Exception as e:
                # collection 不存在或为空时 delete 会报错，忽略即可
                logger.debug("删除旧 chunks 跳过", name=name, error=str(e))

        # 没有 changed 文件（只有 removed）→ 直接更新状态返回
        if not changed:
            self.state[name] = current_files
            self._save_state()
            return IngestStats(name, len(added), len(updated), len(removed), 0)

        # ★ B15 修复：只加载 changed 集合的文件，而非全部
        documents = []
        for rel_path in changed:
            full_path = os.path.join(source_dir, rel_path)
            try:
                loader = TextLoader(full_path, encoding="utf-8")
                documents.extend(loader.load())
            except Exception as e:
                logger.warning("加载文件失败", path=rel_path, error=str(e))

        if not documents:
            # 更新状态以反映 removed
            self.state[name] = current_files
            self._save_state()
            return IngestStats(name, len(added), len(updated), len(removed), 0)

        # 给每个文档打上 source 元数据（用于后续按 source 删除/去重）
        for doc in documents:
            if "source" not in doc.metadata or not doc.metadata["source"]:
                doc.metadata["source"] = doc.metadata.get("source", "")

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=CHUNK_SIZE,
            chunk_overlap=CHUNK_OVERLAP,
            separators=["\n## ", "\n### ", "\n", " ", ""],
        )
        chunks = splitter.split_documents(documents)

        Chroma.from_documents(
            documents=chunks,
            embedding=self.embeddings,
            collection_name=name,
            persist_directory=self.chroma_dir,
        )

        self.state[name] = current_files
        self._save_state()

        logger.info("collection 增量注入完成", name=name,
                    added=len(added), updated=len(updated), removed=len(removed),
                    chunks=len(chunks))
        return IngestStats(name, len(added), len(updated), len(removed), len(chunks))

    def ingest_all(self) -> list[IngestStats]:
        stats = []
        for name, source_dir in COLLECTIONS.items():
            stats.append(self.ingest_collection(name, source_dir))
        return stats


def ingest_all():
    ingester = IncrementalIngester()
    return ingester.ingest_all()


if __name__ == "__main__":
    ingest_all()
