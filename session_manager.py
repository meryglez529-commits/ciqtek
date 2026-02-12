"""
会话状态管理
V1 使用内存存储，后续可切换为 Redis
"""
import time
from typing import Optional


class SessionState:
    """单个会话的状态"""
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.turn_count = 0
        self.history: list[dict] = []  # [{"role": "user"|"assistant", "content": "..."}]
        self.current_product_line: Optional[str] = None
        self.mentioned_models: list[str] = []
        self.has_left_contact = False
        self.contact_info: dict = {}  # {name, phone, unit}
        self.last_intent: Optional[str] = None
        self.lead_prompted = False  # 上一轮是否做了留资引导
        self.created_at = time.time()
        self.updated_at = time.time()

    def add_user_message(self, content: str):
        self.history.append({"role": "user", "content": content})
        self.turn_count += 1
        self.updated_at = time.time()

    def add_assistant_message(self, content: str):
        self.history.append({"role": "assistant", "content": content})
        self.updated_at = time.time()

    def update_models(self, models: list[str]):
        for m in models:
            if m not in self.mentioned_models:
                self.mentioned_models.append(m)

    def get_recent_history(self, max_turns: int = 6) -> list[dict]:
        """获取最近的对话历史（用于传给 LLM）"""
        return self.history[-(max_turns * 2):]

    def set_contact(self, info: dict):
        self.contact_info.update(info)
        if info.get("phone") or info.get("email"):
            self.has_left_contact = True


class SessionManager:
    """会话管理器"""
    def __init__(self, ttl_seconds: int = 3600):
        self._sessions: dict[str, SessionState] = {}
        self._ttl = ttl_seconds

    def get_or_create(self, session_id: str) -> SessionState:
        self._cleanup_expired()
        if session_id not in self._sessions:
            self._sessions[session_id] = SessionState(session_id)
        return self._sessions[session_id]

    def _cleanup_expired(self):
        """清理过期会话"""
        now = time.time()
        expired = [
            sid for sid, s in self._sessions.items()
            if now - s.updated_at > self._ttl
        ]
        for sid in expired:
            del self._sessions[sid]


# 全局实例
session_mgr = SessionManager()
