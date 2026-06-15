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
        """增量注入单个 collection"""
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

        loader = DirectoryLoader(
            source_dir,
            glob="**/*.md",
            loader_cls=TextLoader,
            loader_kwargs={"encoding": "utf-8"},
        )
        documents = loader.load()
        if not documents:
            return IngestStats(name, 0, 0, 0, 0)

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

        logger.info("collection 注入完成", name=name, chunks=len(chunks))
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
