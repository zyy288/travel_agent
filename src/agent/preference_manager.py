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
        """确保 user_preferences 表存在"""
        conn = self._get_connection()
        if not conn:
            return False

        try:
            with conn.cursor() as cur:
                # 检查表是否存在，如果不存在则创建
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS user_preferences (
                        id SERIAL PRIMARY KEY,
                        user_id VARCHAR(255) UNIQUE NOT NULL,
                        attractions_preferences JSONB DEFAULT '{}',
                        accommodation_preferences JSONB DEFAULT '{}',
                        transportation_preferences JSONB DEFAULT '{}',
                        dining_preferences JSONB DEFAULT '{}',
                        budget_preferences JSONB DEFAULT '{}',
                        travel_style VARCHAR(255) DEFAULT '',
                        created_at TIMESTAMP DEFAULT NOW(),
                        updated_at TIMESTAMP DEFAULT NOW()
                    );
                """)
                # 创建索引
                cur.execute("""
                    CREATE INDEX IF NOT EXISTS idx_user_preferences_user_id
                    ON user_preferences(user_id);
                """)
                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Failed to create table: {e}")
            return False

    def save_preferences(
        self,
        user_id: str,
        preferences: Optional[Dict[str, Any]] = None
    ) -> bool:
        """
        保存用户偏好到数据库

        Args:
            user_id: 用户ID（必须提供）
            preferences: 偏好字典

        Returns:
            是否保存成功
        """
        if not user_id:
            logger.warning("No user_id provided, skipping preference save")
            return False

        if not preferences:
            return False

        conn = self._get_connection()
        if not conn:
            logger.warning("Database not available, skipping preference save")
            return False

        try:
            self._ensure_table_exists()

            with conn.cursor() as cur:
                # 检查该 user_id 是否已存在
                cur.execute("SELECT id FROM user_preferences WHERE user_id = %s", (user_id,))
                exists = cur.fetchone()

                # travel_style 是字符串，需要单独处理
                travel_style = preferences.get("travel_style", "")
                if isinstance(travel_style, dict):
                    travel_style = travel_style.get("style", "") if travel_style else ""
                if not isinstance(travel_style, str):
                    travel_style = str(travel_style) if travel_style else ""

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
                        WHERE user_id = %s
                    """, (
                        Json(preferences.get("attractions_preferences", {})),
                        Json(preferences.get("accommodation_preferences", {})),
                        Json(preferences.get("transportation_preferences", {})),
                        Json(preferences.get("dining_preferences", {})),
                        Json(preferences.get("budget_preferences", {})),
                        travel_style,
                        user_id
                    ))
                else:
                    # 插入新记录
                    cur.execute("""
                        INSERT INTO user_preferences (
                            user_id,
                            attractions_preferences,
                            accommodation_preferences,
                            transportation_preferences,
                            dining_preferences,
                            budget_preferences,
                            travel_style
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """, (
                        user_id,
                        Json(preferences.get("attractions_preferences", {})),
                        Json(preferences.get("accommodation_preferences", {})),
                        Json(preferences.get("transportation_preferences", {})),
                        Json(preferences.get("dining_preferences", {})),
                        Json(preferences.get("budget_preferences", {})),
                        travel_style
                    ))

                conn.commit()
                logger.info(f"Preferences saved for user_id: {user_id}")
                return True

        except Exception as e:
            logger.error(f"Failed to save preferences: {e}")
            try:
                conn.rollback()
            except:
                pass
            return False

    def get_preferences(
        self,
        user_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        从数据库获取用户偏好

        Args:
            user_id: 用户ID（必须提供）

        Returns:
            偏好字典，如果不存在则返回 None
        """
        if not user_id:
            return None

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
                    WHERE user_id = %s
                """, (user_id,))

                row = cur.fetchone()
                if row:
                    return {
                        "attractions_preferences": row[0] or {},
                        "accommodation_preferences": row[1] or {},
                        "transportation_preferences": row[2] or {},
                        "dining_preferences": row[3] or {},
                        "budget_preferences": row[4] or {},
                        "travel_style": row[5] or ""
                    }
                return None

        except Exception as e:
            logger.error(f"Failed to get preferences: {e}")
            return None

    def has_preferences(
        self,
        user_id: str
    ) -> bool:
        """检查用户是否有保存的偏好"""
        if not user_id:
            return False
        prefs = self.get_preferences(user_id=user_id)
        return prefs is not None

    def delete_preferences(self, user_id: str) -> bool:
        """删除用户偏好"""
        if not user_id:
            return False

        conn = self._get_connection()
        if not conn:
            return False

        try:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM user_preferences WHERE user_id = %s", (user_id,))
                conn.commit()
                logger.info(f"Preferences deleted for user_id: {user_id}")
                return True
        except Exception as e:
            logger.error(f"Failed to delete preferences: {e}")
            try:
                conn.rollback()
            except:
                pass
            return False


# 全局单例
_preference_manager: Optional[PreferenceManager] = None


def get_preference_manager() -> PreferenceManager:
    """获取全局偏好管理器单例"""
    global _preference_manager
    if _preference_manager is None:
        _preference_manager = PreferenceManager()
    return _preference_manager