from __future__ import annotations

import time
import uuid
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Sequence


class MessagePriority(int, Enum):
    LOW = 0
    NORMAL = 5
    HIGH = 9
    CRITICAL = 15


@dataclass
class MessageEnvelope:
    task_id: str
    task_name: str
    args: tuple = ()
    kwargs: dict = field(default_factory=dict)
    priority: int = MessagePriority.NORMAL
    eta: Optional[float] = None
    retries: int = 0
    max_retries: int = 3
    headers: dict = field(default_factory=dict)
    reply_to: Optional[str] = None
    correlation_id: Optional[str] = None
    timestamp: float = field(default_factory=time.time)
    expires: Optional[float] = None
    delivery_tag: Optional[str] = None
    queue: Optional[str] = None
    worker_id: Optional[str] = None
    root_id: Optional[str] = None
    parent_id: Optional[str] = None
    group_id: Optional[str] = None
    chord_id: Optional[str] = None
    origin: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["args"] = list(data["args"])
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> MessageEnvelope:
        data = dict(data)
        if "args" in data:
            data["args"] = tuple(data["args"])
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)

    def is_expired(self) -> bool:
        if self.expires is None:
            return False
        return time.time() > self.expires

    def generate_delivery_tag(self) -> str:
        if self.delivery_tag is None:
            self.delivery_tag = uuid.uuid4().hex
        return self.delivery_tag


@dataclass
class HeartbeatPayload:
    worker_id: str
    timestamp: float
    active_tasks: int = 0
    load: float = 0.0
    processed: int = 0
    pid: int = 0
    hostname: str = ""
    queues: List[str] = field(default_factory=list)
    state: str = "RUNNING"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> HeartbeatPayload:
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)


@dataclass
class QueueInfo:
    name: str
    length: int = 0
    consumers: int = 0
    unacked: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class Broker(ABC):

    def __init__(self, url: str, **kwargs: Any) -> None:
        self.url = url
        self._connected = False
        self._default_queue = kwargs.get("default_queue", "taskorbit.default")
        self._result_ttl = kwargs.get("result_ttl", 86400)
        self._visibility_timeout = kwargs.get("visibility_timeout", 3600)
        self._prefetch_count = kwargs.get("prefetch_count", 4)
        self._serializer = kwargs.get("serializer", "msgpack")

    @property
    def connected(self) -> bool:
        return self._connected

    @abstractmethod
    async def connect(self) -> None:
        ...

    @abstractmethod
    async def disconnect(self) -> None:
        ...

    @abstractmethod
    async def publish(
        self,
        queue: str,
        message: MessageEnvelope,
        priority: int = MessagePriority.NORMAL,
        eta: Optional[float] = None,
    ) -> str:
        ...

    @abstractmethod
    async def consume(
        self,
        queue: str,
        callback: Callable[[MessageEnvelope], Any],
        prefetch_count: int = 1,
    ) -> None:
        ...

    @abstractmethod
    async def acknowledge(self, delivery_tag: str) -> None:
        ...

    @abstractmethod
    async def reject(self, delivery_tag: str, requeue: bool = True) -> None:
        ...

    @abstractmethod
    async def get_queue_length(self, queue: str) -> int:
        ...

    @abstractmethod
    async def purge(self, queue: str) -> int:
        ...

    @abstractmethod
    async def declare_queue(self, queue: str) -> None:
        ...

    @abstractmethod
    async def heartbeat_send(self, worker_id: str, payload: HeartbeatPayload) -> None:
        ...

    @abstractmethod
    async def heartbeat_check(self, worker_id: str) -> Optional[HeartbeatPayload]:
        ...

    @abstractmethod
    async def get_dead_workers(self, timeout: float = 60.0) -> List[str]:
        ...

    @abstractmethod
    async def reclaim_tasks(self, worker_id: str) -> List[MessageEnvelope]:
        ...

    @abstractmethod
    async def store_result(
        self, task_id: str, result: Dict[str, Any], ttl: Optional[int] = None
    ) -> None:
        ...

    @abstractmethod
    async def get_result(self, task_id: str) -> Optional[Dict[str, Any]]:
        ...

    @abstractmethod
    async def delete_result(self, task_id: str) -> bool:
        ...

    @abstractmethod
    async def get_queue_info(self, queue: str) -> QueueInfo:
        ...

    async def publish_envelope(
        self, queue: str, envelope: MessageEnvelope
    ) -> str:
        envelope.generate_delivery_tag()
        envelope.queue = queue
        if envelope.eta and envelope.eta > time.time():
            return await self.publish(
                queue, envelope, priority=envelope.priority, eta=envelope.eta
            )
        return await self.publish(queue, envelope, priority=envelope.priority)

    async def __aenter__(self) -> Broker:
        await self.connect()
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        await self.disconnect()
