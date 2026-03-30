"""用户认证模块 - 处理用户注册、登录、token 验证"""

import os
import time
import uuid
import logging
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

# 尝试导入数据库相关库
try:
    import psycopg2
    DB_AVAILABLE = True
except ImportError:
    logger.warning("psycopg2 not installed, auth module disabled")
    DB_AVAILABLE = False


class AuthManager:
    """认证管理器 - 封装用户认证相关数据库操作"""

    def __init__(self, database_url: Optional[str] = None):
        """
        初始化认证管理器

        Args:
            database_url: PostgreSQL连接字符串，默认从环境变量读取
        """
        self.database_url = database_url or os.getenv("DATABASE_URL")
        self._conn = None

        if not self.database_url:
            logger.warning("DATABASE_URL not configured, auth disabled")

    def _get_connection(self):
        """获取数据库连接"""
        if not DB_AVAILABLE or not self.database_url:
            return None

        try:
            if self._conn is None or self._conn.closed:
                # Supabase 兼容：添加 SSL 支持
                self._conn = psycopg2.connect(
                    self.database_url,
                    sslmode='require'
                )
            return self._conn
        except Exception as e:
            logger.error(f"Database connection failed: {e}")
            return None

    def _ensure_table_exists(self) -> bool:
        """确保 users 表存在"""
        conn = self._get_connection()
        if not conn:
            return False

        try:
            with conn.cursor() as cur:
                # 创建用户表
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS users (
                        id SERIAL PRIMARY KEY,
                        user_id VARCHAR(255) UNIQUE NOT NULL,
                        username VARCHAR(255) UNIQUE NOT NULL,
                        password VARCHAR(255) NOT NULL,
                        created_at TIMESTAMP DEFAULT NOW()
                    );
                """)
                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Failed to create tables: {e}")
            return False

    def register(self, username: str, password: str) -> Dict[str, Any]:
        """
        用户注册

        Args:
            username: 用户名
            password: 密码

        Returns:
            {"success": bool, "message": str, "user_id": str}
        """
        if not DB_AVAILABLE or not self.database_url:
            return {"success": False, "message": "数据库未配置"}

        self._ensure_table_exists()

        conn = self._get_connection()
        if not conn:
            return {"success": False, "message": "数据库连接失败"}

        try:
            user_id = str(uuid.uuid4())
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO users (user_id, username, password) VALUES (%s, %s, %s)",
                    (user_id, username, password)
                )
                conn.commit()

            logger.info(f"新用户注册: {username} (user_id: {user_id})")
            return {"success": True, "message": "注册成功", "user_id": user_id}

        except psycopg2.IntegrityError:
            return {"success": False, "message": "用户名已存在"}
        except Exception as e:
            logger.error(f"注册失败: {e}")
            return {"success": False, "message": f"注册失败: {str(e)}"}

    def login(self, username: str, password: str) -> Dict[str, Any]:
        """
        用户登录

        Args:
            username: 用户名
            password: 密码

        Returns:
            {"success": bool, "message": str, "user_id": str, "token": str}
        """
        if not DB_AVAILABLE or not self.database_url:
            return {"success": False, "message": "数据库未配置"}

        conn = self._get_connection()
        if not conn:
            return {"success": False, "message": "数据库连接失败"}

        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT user_id, username FROM users WHERE username = %s AND password = %s",
                    (username, password)
                )
                row = cur.fetchone()

                if row:
                    user_id = row[0]
                    # 生成简单 token（用户名:user_id:时间戳）
                    token = f"{username}:{user_id}:{int(time.time())}"
                    logger.info(f"用户登录成功: {username}")
                    return {
                        "success": True,
                        "message": "登录成功",
                        "user_id": user_id,
                        "username": username,
                        "token": token
                    }
                else:
                    return {"success": False, "message": "用户名或密码错误"}

        except Exception as e:
            logger.error(f"登录失败: {e}")
            return {"success": False, "message": f"登录失败: {str(e)}"}

    def verify_token(self, token: str) -> Optional[Dict[str, Any]]:
        """
        验证 token

        Args:
            token: token 字符串

        Returns:
            {"user_id": str, "username": str} 或 None
        """
        if not token:
            return None

        try:
            # 格式: username:user_id:timestamp
            parts = token.split(":")
            if len(parts) >= 2:
                return {
                    "user_id": parts[1],
                    "username": parts[0]
                }
        except Exception as e:
            logger.error(f"Token 验证失败: {e}")

        return None


# 全局认证管理器实例
_auth_manager: Optional[AuthManager] = None


def get_auth_manager() -> AuthManager:
    """获取全局认证管理器单例"""
    global _auth_manager
    if _auth_manager is None:
        _auth_manager = AuthManager()
    return _auth_manager