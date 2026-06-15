"""种子知识库注入脚本 — 将 data/raw/ 下的文档注入 ChromaDB"""
import sys
import os

# 确保项目根目录在 path 中
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.core.ingest import IncrementalIngester


def main():
    print("=" * 50)
    print("开始注入知识库...")
    print("=" * 50)

    ingester = IncrementalIngester()
    stats = ingester.ingest_all()

    print("\n注入结果:")
    print("-" * 50)
    total_chunks = 0
    for s in stats:
        status = "✅" if s.chunks_created > 0 or (s.files_added == 0 and s.files_updated == 0) else "⏭️"
        print(f"  {status} {s.collection}: {s.files_added} 新增, {s.files_updated} 更新, {s.files_removed} 删除, {s.chunks_created} 分块")
        total_chunks += s.chunks_created

    print("-" * 50)
    print(f"总计: {total_chunks} 个分块已注入 ChromaDB")
    print("=" * 50)


if __name__ == "__main__":
    main()
