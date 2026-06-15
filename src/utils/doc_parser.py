"""文档解析器 — 支持 PDF / Word / Markdown / TXT / CSV / JSON"""
from __future__ import annotations

import io
from pathlib import Path

import structlog

logger = structlog.get_logger()

# 支持的扩展名 → MIME 类型映射
SUPPORTED_EXTENSIONS = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".doc": "application/msword",
    ".md": "text/markdown",
    ".txt": "text/plain",
    ".csv": "text/csv",
    ".json": "application/json",
    ".html": "text/html",
    ".htm": "text/html",
    ".log": "text/plain",
    ".py": "text/plain",
    ".js": "text/plain",
    ".ts": "text/plain",
    ".java": "text/plain",
    ".go": "text/plain",
    ".rs": "text/plain",
    ".sql": "text/plain",
    ".yaml": "text/plain",
    ".yml": "text/plain",
    ".xml": "text/plain",
}


def parse_document(filename: str, content: bytes) -> str:
    """
    根据文件扩展名解析文档内容，返回纯文本。

    Args:
        filename: 原始文件名（用于判断类型）
        content: 文件的原始字节内容

    Returns:
        解析后的纯文本

    Raises:
        ValueError: 不支持的文件类型或解析失败
    """
    ext = Path(filename).suffix.lower()

    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"不支持的文件类型: {ext}（支持: PDF, Word, Markdown, TXT, CSV, JSON, HTML, 代码文件）")

    try:
        if ext == ".pdf":
            return _parse_pdf(content)
        elif ext in (".docx", ".doc"):
            return _parse_docx(content)
        elif ext == ".html" or ext == ".htm":
            return _parse_html(content)
        else:
            # 所有文本类文件（md/txt/csv/json/code）直接 UTF-8 解码
            return _parse_text(content)
    except ValueError:
        raise
    except Exception as e:
        logger.error("文档解析失败", filename=filename, ext=ext, error=str(e))
        raise ValueError(f"文档解析失败: {e}")


def _parse_pdf(content: bytes) -> str:
    """解析 PDF 文件"""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(content))
    pages = []
    for page in reader.pages:
        text = page.extract_text()
        if text:
            pages.append(text.strip())

    if not pages:
        raise ValueError("PDF 内容为空或无法提取文本（可能是扫描件）")

    return "\n\n".join(pages)


def _parse_docx(content: bytes) -> str:
    """解析 Word 文档（.docx / .doc）"""
    import docx

    doc = docx.Document(io.BytesIO(content))
    paragraphs = []

    # 段落
    for para in doc.paragraphs:
        text = para.text.strip()
        if text:
            paragraphs.append(text)

    # 表格
    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                paragraphs.append(" | ".join(cells))

    if not paragraphs:
        raise ValueError("Word 文档内容为空")

    return "\n\n".join(paragraphs)


def _parse_html(content: bytes) -> str:
    """解析 HTML 文件，提取纯文本"""
    import re

    # 解码
    try:
        html_text = content.decode("utf-8")
    except UnicodeDecodeError:
        html_text = content.decode("gbk", errors="replace")

    # 移除 script 和 style
    html_text = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", html_text, flags=re.DOTALL | re.IGNORECASE)
    # 移除标签
    text = re.sub(r"<[^>]+>", "", html_text)
    # 解码 HTML 实体
    text = text.replace("&nbsp;", " ").replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&").replace("&quot;", '"')
    # 压缩空白
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n".join(lines)


def _parse_text(content: bytes) -> str:
    """解析纯文本类文件"""
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        return content.decode("gbk", errors="replace")


def get_file_summary(text: str, max_length: int = 500) -> str:
    """获取文档摘要（取前 N 字符，按句/行截断）"""
    if len(text) <= max_length:
        return text

    # 尝试按句号截断
    truncated = text[:max_length]
    last_period = max(truncated.rfind("。"), truncated.rfind("."), truncated.rfind("\n"))
    if last_period > max_length // 2:
        return truncated[:last_period + 1]
    return truncated + "..."
