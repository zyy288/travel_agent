"""用户偏好管理器 - 负责用户偏好的数据库存储和读取"""

import os
import json
import logging
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

# 尝试导入数据库相关库
try:
    import psycopg2
    from psycopg2.extras import Json
    DB_AVAILABLE = True
except ImportError:
    logger.warning("psycopg2 not installed, using dummy implementation")
    DB_AVAILABLE = False


class PreferenceManager:
    """用户偏好管理器 - 封装数据库操作"""

    def __init__(self, database_url: Optional[str] = None):
        """
        初始化偏好管理器

        Args:
            database_url: PostgreSQL连接字符串，默认从环境变量读取
        """
        self.database_url = database_url or os.getenv("DATABASE_URL")
        self._conn = None

        if not self.database_url:
            logger.warning("DATABASE_URL not configured, preference persistence disabled")

    def _get_connection(self):
        """获取数据库连接"""
        if not DB_AVAILABLE or not self.database_url:
            return None

        try:
            if self._conn is None or self._conn.closed:
                self._conn = psycopg2.connect(self.database_url)
            return self._conn
        except Exception as e:
            logger.error(f"Database connection failed: {e}")
            return None

    def _ensure_table_exists(self) -> bool:
        """确保 user_preferences 表存在"""
        conn = self._get_connection()
        if not conn:
            return False

        try:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS user_preferences (
                        id SERIAL PRIMARY KEY,
                        session_id VARCHAR(255) UNIQUE NOT NULL,
                        attractions_preferences JSONB DEFAULT '{}',
                        accommodation_preferences JSONB DEFAULT '{}',
                        transportation_preferences JSONB DEFAULT '{}',
                        dining_preferences JSONB DEFAULT '{}',
                        budget_preferences JSONB DEFAULT '{}',
                        travel_style JSONB DEFAULT '{}',
                        created_at TIMESTAMP DEFAULT NOW(),
                        updated_at TIMESTAMP DEFAULT NOW()
                    );
                """)
                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Failed to create table: {e}")
            return False

    def save_preferences(self, session_id: str, preferences: Dict[str, Any]) -> bool:
        """
        保存用户偏好到数据库

        Args:
            session_id: 用户会话ID
            preferences: 偏好字典

        Returns:
            是否保存成功
        """
        conn = self._get_connection()
        if not conn:
            logger.warning("Database not available, skipping preference save")
            return False

        try:
            self._ensure_table_exists()

            with conn.cursor() as cur:
                # 检查是否已存在
                cur.execute("SELECT id FROM user_preferences WHERE session_id = %s", (session_id,))
                exists = cur.fetchone()

                if exists:
                    # 更新现有记录
                    cur.execute("""
                        UPDATE user_preferences
                        SET attractions_preferences = %s,
                            accommodation_preferences = %s,
                            transportation_preferences = %s,
                            dining_preferences = %s,
                            budget_preferences = %s,
                            travel_style = %s,
                            updated_at = NOW()
                        WHERE session_id = %s
                    """, (
                        Json(preferences.get("attractions_preferences", {})),
                        Json(preferences.get("accommodation_preferences", {})),
                        Json(preferences.get("transportation_preferences", {})),
                        Json(preferences.get("dining_preferences", {})),
                        Json(preferences.get("budget_preferences", {})),
                        Json(preferences.get("travel_style", {})),
                        session_id
                    ))
                else:
                    # 插入新记录
                    cur.execute("""
                        INSERT INTO user_preferences (
                            session_id,
                            attractions_preferences,
                            accommodation_preferences,
                            transportation_preferences,
                            dining_preferences,
                            budget_preferences,
                            travel_style
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """, (
                        session_id,
                        Json(preferences.get("attractions_preferences", {})),
                        Json(preferences.get("accommodation_preferences", {})),
                        Json(preferences.get("transportation_preferences", {})),
                        Json(preferences.get("dining_preferences", {})),
                        Json(preferences.get("budget_preferences", {})),
                        Json(preferences.get("travel_style", {}))
                    ))

                conn.commit()
                logger.info(f"Preferences saved for session: {session_id}")
                return True

        except Exception as e:
            logger.error(f"Failed to save preferences: {e}")
            conn.rollback()
            return False

    def get_preferences(self, session_id: str) -> Optional[Dict[str, Any]]:
        """
        从数据库获取用户偏好

        Args:
            session_id: 用户会话ID

        Returns:
            偏好字典，如果不存在则返回 None
        """
        conn = self._get_connection()
        if not conn:
            return None

        try:
            self._ensure_table_exists()

            with conn.cursor() as cur:
                cur.execute("""
                    SELECT
                        attractions_preferences,
                        accommodation_preferences,
                        transportation_preferences,
                        dining_preferences,
                        budget_preferences,
                        travel_style
                    FROM user_preferences
                    WHERE session_id = %s
                """, (session_id,))

                row = cur.fetchone()
                if row:
                    return {
                        "attractions_preferences": row[0] or {},
                        "accommodation_preferences": row[1] or {},
                        "transportation_preferences": row[2] or {},
                        "dining_preferences": row[3] or {},
                        "budget_preferences": row[4] or {},
                        "travel_style": row[5] or {}
                    }
                return None

        except Exception as e:
            logger.error(f"Failed to get preferences: {e}")
            return None

    def has_preferences(self, session_id: str) -> bool:
        """检查用户是否有保存的偏好"""
        prefs = self.get_preferences(session_id)
        return prefs is not None

    def delete_preferences(self, session_id: str) -> bool:
        """删除用户偏好"""
        conn = self._get_connection()
        if not conn:
            return False

        try:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM user_preferences WHERE session_id = %s", (session_id,))
                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Failed to delete preferences: {e}")
            conn.rollback()
            return False


# 全局单例
_preference_manager: Optional[PreferenceManager] = None


def get_preference_manager() -> PreferenceManager:
    """获取全局偏好管理器单例"""
    global _preference_manager
    if _preference_manager is None:
        _preference_manager = PreferenceManager()
    return _preference_manager