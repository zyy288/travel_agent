"""会话记忆管理器 - 提供可插拔的会话存储架构"""

import os
import uuid
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import threading
import logging

logger = logging.getLogger(__name__)


# ==================== 存储接口抽象层 ====================

class SessionStorage(ABC):
    """会话存储抽象接口"""

    @abstractmethod
    def get(self, session_id: str) -> Optional[Dict[str, Any]]:
        """获取会话状态"""
        pass

    @abstractmethod
    def save(self, session_id: str, state: Dict[str, Any]) -> None:
        """保存会话状态"""
        pass

    @abstractmethod
    def delete(self, session_id: str) -> bool:
        """删除会话"""
        pass

    @abstractmethod
    def cleanup_expired(self, max_age_seconds: int) -> int:
        """清理过期会话，返回清理数量"""
        pass


# ==================== 内存存储实现 ====================

class InMemorySessionStorage(SessionStorage):
    """内存会话存储实现"""

    def __init__(self):
        self._sessions: Dict[str, Dict[str, Any]] = {}
        self._timestamps: Dict[str, float] = {}  # session_id -> last_access_time
        self._lock = threading.RLock()

    def get(self, session_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            if session_id in self._sessions:
                self._timestamps[session_id] = time.time()
                return self._sessions[session_id].copy()
            return None

    def save(self, session_id: str, state: Dict[str, Any]) -> None:
        with self._lock:
            self._sessions[session_id] = state.copy()
            self._timestamps[session_id] = time.time()

    def delete(self, session_id: str) -> bool:
        with self._lock:
            if session_id in self._sessions:
                del self._sessions[session_id]
                del self._timestamps[session_id]
                return True
            return False

    def cleanup_expired(self, max_age_seconds: int) -> int:
        with self._lock:
            now = time.time()
            expired = [
                sid for sid, ts in self._timestamps.items()
                if now - ts > max_age_seconds
            ]
            for sid in expired:
                del self._sessions[sid]
                del self._timestamps[sid]
            return len(expired)


# ==================== PostgreSQL 存储实现 ====================

class PostgreSQLSessionStorage(SessionStorage):
    """PostgreSQL 会话存储实现"""

    def __init__(self, database_url: str):
        """
        初始化 PostgreSQL 存储

        Args:
            database_url: PostgreSQL 连接字符串
        """
        self.database_url = database_url
        self._conn = None
        self._ensure_table_exists()

    def _get_connection(self):
        """获取数据库连接"""
        try:
            if self._conn is None or self._conn.closed:
                import psycopg2
                # Supabase 兼容：添加 SSL 支持
                self._conn = psycopg2.connect(
                    self.database_url,
                    sslmode='require'
                )
            return self._conn
        except Exception as e:
            logger.error(f"Database connection failed: {e}")
            return None

    def _ensure_table_exists(self) -> None:
        """确保 user_sessions 表存在"""
        conn = self._get_connection()
        if not conn:
            return

        try:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS user_sessions (
                        session_id VARCHAR(255) PRIMARY KEY,
                        state JSONB NOT NULL DEFAULT '{}',
                        created_at TIMESTAMP DEFAULT NOW(),
                        updated_at TIMESTAMP DEFAULT NOW()
                    );
                    CREATE INDEX IF NOT EXISTS idx_user_sessions_updated_at ON user_sessions(updated_at);
                """)
                conn.commit()
        except Exception as e:
            logger.error(f"Failed to create user_sessions table: {e}")

    def get(self, session_id: str) -> Optional[Dict[str, Any]]:
        conn = self._get_connection()
        if not conn:
            return None

        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT state FROM user_sessions WHERE session_id = %s",
                    (session_id,)
                )
                row = cur.fetchone()
                if row:
                    # 更新最后访问时间
                    cur.execute(
                        "UPDATE user_sessions SET updated_at = NOW() WHERE session_id = %s",
                        (session_id,)
                    )
                    conn.commit()
                    return row[0]
                return None
        except Exception as e:
            logger.error(f"Failed to get session: {e}")
            return None

    def save(self, session_id: str, state: Dict[str, Any]) -> None:
        conn = self._get_connection()
        if not conn:
            return

        try:
            import json
            with conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO user_sessions (session_id, state, created_at, updated_at)
                    VALUES (%s, %s, NOW(), NOW())
                    ON CONFLICT (session_id) DO UPDATE SET
                        state = EXCLUDED.state,
                        updated_at = NOW()
                """, (session_id, json.dumps(state)))
                conn.commit()
        except Exception as e:
            logger.error(f"Failed to save session: {e}")

    def delete(self, session_id: str) -> bool:
        conn = self._get_connection()
        if not conn:
            return False

        try:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM user_sessions WHERE session_id = %s", (session_id,))
                deleted = cur.rowcount > 0
                conn.commit()
                return deleted
        except Exception as e:
            logger.error(f"Failed to delete session: {e}")
            return False

    def cleanup_expired(self, max_age_seconds: int) -> int:
        conn = self._get_connection()
        if not conn:
            return 0

        try:
            with conn.cursor() as cur:
                cur.execute("""
                    DELETE FROM user_sessions
                    WHERE updated_at < NOW() - INTERVAL '%s seconds'
                """, (max_age_seconds,))
                deleted = cur.rowcount
                conn.commit()
                return deleted
        except Exception as e:
            logger.error(f"Failed to cleanup expired sessions: {e}")
            return 0


# ==================== 会话状态数据结构 ====================

@dataclass
class SessionState:
    """会话状态数据"""
    session_id: str
    conversation_history: List[Dict[str, str]] = field(default_factory=list)  # [{"role": "user/assistant", "content": "..."}]
    trip_preferences: Optional[Dict[str, Any]] = None
    itinerary: Optional[str] = None
    hotels_table: List[Dict[str, Any]] = field(default_factory=list)
    attractions_table: List[Dict[str, Any]] = field(default_factory=list)
    restaurants_table: List[Dict[str, Any]] = field(default_factory=list)
    ticket_notes: Optional[str] = None
    city_recommendations: Optional[str] = None
    route_notes: Optional[str] = None
    conversation_round: int = 0
    evaluation: Optional[Dict[str, Any]] = None
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典，用于存储"""
        return {
            "session_id": self.session_id,
            "conversation_history": self.conversation_history,
            "trip_preferences": self.trip_preferences,
            "itinerary": self.itinerary,
            "hotels_table": self.hotels_table,
            "attractions_table": self.attractions_table,
            "restaurants_table": self.restaurants_table,
            "ticket_notes": self.ticket_notes,
            "city_recommendations": self.city_recommendations,
            "route_notes": self.route_notes,
            "conversation_round": self.conversation_round,
            "evaluation": self.evaluation,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "SessionState":
        """从字典创建"""
        return cls(
            session_id=data.get("session_id", ""),
            conversation_history=data.get("conversation_history", []),
            trip_preferences=data.get("trip_preferences"),
            itinerary=data.get("itinerary"),
            hotels_table=data.get("hotels_table", []),
            attractions_table=data.get("attractions_table", []),
            restaurants_table=data.get("restaurants_table", []),
            ticket_notes=data.get("ticket_notes"),
            city_recommendations=data.get("city_recommendations"),
            route_notes=data.get("route_notes"),
            conversation_round=data.get("conversation_round", 0),
            evaluation=data.get("evaluation"),
            created_at=data.get("created_at", time.time()),
            updated_at=data.get("updated_at", time.time()),
        )


# ==================== SessionManager 核心类 ====================

class SessionManager:
    """会话管理器 - 统一管理会话状态"""

    def __init__(
        self,
        storage: Optional[SessionStorage] = None,
        session_timeout: int = 3600,  # 默认1小时超时
        cleanup_interval: int = 300,   # 默认5分钟清理一次
    ):
        """
        初始化会话管理器

        Args:
            storage: 存储后端（默认使用内存存储）
            session_timeout: 会话超时时间（秒）
            cleanup_interval: 自动清理间隔（秒）
        """
        self._storage = storage or InMemorySessionStorage()
        self._session_timeout = session_timeout
        self._cleanup_interval = cleanup_interval
        self._last_cleanup = time.time()

        # 保护 storage 的锁
        self._lock = threading.RLock()

    def create_session(self) -> str:
        """创建新会话，返回 session_id"""
        session_id = str(uuid.uuid4())
        # 初始化空会话状态
        self._storage.save(session_id, SessionState(session_id=session_id).to_dict())
        logger.info(f"创建新会话: {session_id}")
        return session_id

    def get_session(self, session_id: str) -> Optional[SessionState]:
        """获取会话状态"""
        if not session_id:
            return None

        data = self._storage.get(session_id)
        if data:
            return SessionState.from_dict(data)
        return None

    def update_session(self, session_id: str, state: Dict[str, Any]) -> None:
        """更新会话状态"""
        # 获取现有状态
        existing = self.get_session(session_id)

        if existing:
            # 合并更新
            for key, value in state.items():
                if hasattr(existing, key):
                    setattr(existing, key, value)
            existing.updated_at = time.time()
            self._storage.save(session_id, existing.to_dict())
        else:
            # 创建新会话
            new_state = SessionState(session_id=session_id, **state)
            self._storage.save(session_id, new_state.to_dict())

    def append_conversation(
        self,
        session_id: str,
        role: str,
        content: str
    ) -> None:
        """追加对话历史"""
        session = self.get_session(session_id)
        if session:
            session.conversation_history.append({
                "role": role,
                "content": content,
            })
            session.updated_at = time.time()
            self._storage.save(session_id, session.to_dict())

    def delete_session(self, session_id: str) -> bool:
        """删除会话"""
        result = self._storage.delete(session_id)
        if result:
            logger.info(f"删除会话: {session_id}")
        return result

    def get_conversation_history(self, session_id: str) -> List[Dict[str, str]]:
        """获取对话历史"""
        session = self.get_session(session_id)
        return session.conversation_history if session else []

    def get_previous_state(self, session_id: str) -> Optional[Dict[str, Any]]:
        """获取用于 Agent 的完整状态（兼容现有代码）"""
        session = self.get_session(session_id)
        if not session:
            return None

        return {
            "trip_preferences": session.trip_preferences,
            "ticket_notes": session.ticket_notes,
            "city_recommendations": session.city_recommendations,
            "route_notes": session.route_notes,
            "itinerary": session.itinerary,
            "hotels_table": session.hotels_table,
            "attractions_table": session.attractions_table,
            "restaurants_table": session.restaurants_table,
            "conversation_round": session.conversation_round,
            "conversation_history": session.conversation_history,
            "evaluation": session.evaluation,
        }

    def cleanup_if_needed(self) -> int:
        """定时清理过期会话"""
        now = time.time()
        if now - self._last_cleanup > self._cleanup_interval:
            self._last_cleanup = now
            return self._storage.cleanup_expired(self._session_timeout)
        return 0

    def switch_storage(self, storage: SessionStorage) -> None:
        """切换存储后端（用于未来数据库扩展）"""
        with self._lock:
            self._storage = storage


# ==================== 全局单例 ====================

# 全局会话管理器实例
_session_manager: Optional[SessionManager] = None


def get_session_manager() -> SessionManager:
    """获取全局会话管理器单例"""
    global _session_manager
    if _session_manager is None:
        database_url = os.getenv("DATABASE_URL")
        if database_url:
            try:
                storage = PostgreSQLSessionStorage(database_url)
                logger.info("Using PostgreSQL session storage")
            except Exception as e:
                logger.warning(f"Failed to create PostgreSQL storage, falling back to memory: {e}")
                storage = InMemorySessionStorage()
        else:
            logger.info("DATABASE_URL not set, using in-memory session storage")
            storage = InMemorySessionStorage()
        _session_manager = SessionManager(storage=storage)
    return _session_manager


def init_session_manager(
    storage: Optional[SessionStorage] = None,
    session_timeout: int = 3600,
    cleanup_interval: int = 300,
) -> SessionManager:
    """初始化会话管理器"""
    global _session_manager
    _session_manager = SessionManager(
        storage=storage,
        session_timeout=session_timeout,
        cleanup_interval=cleanup_interval,
    )
    return _session_manager