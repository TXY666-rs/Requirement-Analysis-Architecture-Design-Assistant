"""API Key 加密存储 — AES-256 (Fernet)"""
from __future__ import annotations
import os
import structlog

logger = structlog.get_logger()

KEY_FILE = ".encryption_key"


class KeyStore:
    """API Key 加密/解密工具"""

    def __init__(self):
        from src.config import settings
        key = settings.ENCRYPTION_KEY
        if not key:
            # 尝试从文件恢复
            key_path = os.path.join(os.path.dirname(__file__), '..', '..', KEY_FILE)
            if os.path.exists(key_path):
                with open(key_path, 'r') as f:
                    key = f.read().strip()
                logger.info("从本地文件恢复 ENCRYPTION_KEY")
            else:
                from cryptography.fernet import Fernet
                key = Fernet.generate_key().decode()
                with open(key_path, 'w') as f:
                    f.write(key)
                logger.warning(
                    "ENCRYPTION_KEY 未设置，已自动生成并保存到 .encryption_key 文件。"
                    " 建议将此值写入 .env 的 ENCRYPTION_KEY 字段。"
                )
        else:
            key = key.strip()

        from cryptography.fernet import Fernet
        try:
            self._cipher = Fernet(key.encode() if isinstance(key, str) else key)
        except Exception:
            logger.error("ENCRYPTION_KEY 格式无效，应为 Fernet 生成的 base64 字符串")
            raise

    def encrypt(self, plain: str) -> str:
        """加密明文 API Key"""
        return self._cipher.encrypt(plain.encode()).decode()

    def decrypt(self, cipher_text: str) -> str:
        """解密 API Key"""
        return self._cipher.decrypt(cipher_text.encode()).decode()


# 全局单例
key_store = KeyStore()
