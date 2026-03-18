from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Set

try:
    import redis.asyncio as aioredis
except ImportError:
    aioredis = None

from taskorbit.broker.base import (
    Broker,
    HeartbeatPayload,
    MessageEnvelope,
    MessagePriority,
    QueueInfo,
)

logger = logging.getLogger(__name__)


LUA_ACK_AND_DELETE = """
local removed = redis.call('LREM', KEYS[1], 1, ARGV[1])
if removed > 0 then
    redis.call('DEL', KEYS[2])
    return 1
end
return 0
"""

LUA_HEARTBEAT_UPDATE = """
redis.call('HSET', KEYS[1], ARGV[1], ARGV[2])
redis.call('ZADD', KEYS[2], ARGV[3], ARGV[1])
return 1
"""

LUA_MOVE_DELAYED = """
local tasks = redis.call('ZRANGEBYSCORE', KEYS[1], '-inf', ARGV[1], 'LIMIT', 0, ARGV[2])
if #tasks > 0 then
    for i, task in ipairs(tasks) do
        local data = redis.call('HGET', KEYS[3], task)
        if data then
            local envelope = cjson.decode(data)
            local queue = envelope['queue'] or KEYS[2]
            redis.call('LPUSH', queue, data)
            redis.call('HDEL', KEYS[3], task)
        end
        redis.call('ZREM', KEYS[1], task)
    end
end
return #tasks
"""

LUA_CONSUME_WITH_VISIBILITY = """
local item = redis.call('RPOP', KEYS[1])
if item then
    redis.call('LPUSH', KEYS[2], item)
    redis.call('ZADD', KEYS[3], ARGV[1], item)
    return item
end
return nil
"""

LUA_RECLAIM = """
local tasks = redis.call('LRANGE', KEYS[1], 0, -1)
local reclaimed = {}
for i, task in ipairs(tasks) do
    local data = cjson.decode(task)
    if data['worker_id'] == ARGV[1] then
        table.insert(reclaimed, task)
        redis.call('LREM', KEYS[1], 1, task)
    end
end
return reclaimed
"""


class RedisBroker(Broker):

    QUEUE_PREFIX = "taskorbit:queue:"
    BACKUP_PREFIX = "taskorbit:backup:"
    DELAYED_SET = "taskorbit:delayed"
    DELAYED_DATA = "taskorbit:delayed:data"
    HEARTBEAT_HASH = "taskorbit:heartbeats"
    HEARTBEAT_TIMESTAMPS = "taskorbit:heartbeat:timestamps"
    RESULT_PREFIX = "taskorbit:result:"
    VISIBILITY_SET = "taskorbit:visibility:"
    WORKER_TASKS_PREFIX = "taskorbit:worker:tasks:"
    EVENT_CHANNEL = "taskorbit:events"
    QUEUE_SET = "taskorbit:queues"

    def __init__(
        self,
        url: str = "redis://localhost:6379/0",
        **kwargs: Any,
    ) -> None:
        super().__init__(url, **kwargs)
        self._pool: Optional[aioredis.ConnectionPool] = None
        self._client: Optional[aioredis.Redis] = None
        self._pubsub: Optional[aioredis.client.PubSub] = None
        self._consume_tasks: Dict[str, asyncio.Task] = {}
        self._delayed_task: Optional[asyncio.Task] = None
        self._visibility_task: Optional[asyncio.Task] = None
        self._scripts: Dict[str, Any] = {}
        self._stopping = False
        self._max_connections = kwargs.get("max_connections", 50)
        self._socket_timeout = kwargs.get("socket_timeout", 5.0)
        self._socket_connect_timeout = kwargs.get("socket_connect_timeout", 5.0)
        self._retry_on_timeout = kwargs.get("retry_on_timeout", True)
        self._health_check_interval = kwargs.get("health_check_interval", 30)
        self._decode_responses = False
        self._unacked: Dict[str, MessageEnvelope] = {}
        self._delivery_to_queue: Dict[str, str] = {}
        self._reconnect_delay = 1.0
        self._max_reconnect_delay = 30.0

    async def connect(self) -> None:
        if self._connected:
            return
        if aioredis is None:
            raise ImportError("redis package is required: pip install redis[async]")
        self._pool = aioredis.ConnectionPool.from_url(
            self.url,
            max_connections=self._max_connections,
            socket_timeout=self._socket_timeout,
            socket_connect_timeout=self._socket_connect_timeout,
            retry_on_timeout=self._retry_on_timeout,
            health_check_interval=self._health_check_interval,
            decode_responses=self._decode_responses,
        )
        self._client = aioredis.Redis(connection_pool=self._pool)
        await self._client.ping()
        await self._register_scripts()
        self._delayed_task = asyncio.create_task(self._delayed_loop())
        self._visibility_task = asyncio.create_task(self._visibility_loop())
        self._connected = True
        self._reconnect_delay = 1.0
        logger.info("Connected to Redis at %s", self.url)

    async def _register_scripts(self) -> None:
        self._scripts["ack_delete"] = self._client.register_script(LUA_ACK_AND_DELETE)
        self._scripts["heartbeat"] = self._client.register_script(LUA_HEARTBEAT_UPDATE)
        self._scripts["move_delayed"] = self._client.register_script(LUA_MOVE_DELAYED)
        self._scripts["consume_vis"] = self._client.register_script(
            LUA_CONSUME_WITH_VISIBILITY
        )
        self._scripts["reclaim"] = self._client.register_script(LUA_RECLAIM)

    async def _ensure_connected(self) -> None:
        if not self._connected or self._client is None:
            await self.connect()
            return
        try:
            await self._client.ping()
        except Exception:
            self._connected = False
            await self._reconnect()

    async def _reconnect(self) -> None:
        while not self._stopping:
            try:
                logger.warning(
                    "Attempting reconnection in %.1fs", self._reconnect_delay
                )
                await asyncio.sleep(self._reconnect_delay)
                if self._pool:
                    await self._pool.disconnect()
                self._connected = False
                await self.connect()
                logger.info("Reconnected to Redis")
                return
            except Exception as exc:
                logger.error("Reconnection failed: %s", exc)
                self._reconnect_delay = min(
                    self._reconnect_delay * 2, self._max_reconnect_delay
                )

    async def disconnect(self) -> None:
        self._stopping = True
        for task in self._consume_tasks.values():
            task.cancel()
        if self._delayed_task:
            self._delayed_task.cancel()
        if self._visibility_task:
            self._visibility_task.cancel()
        tasks_to_wait = list(self._consume_tasks.values())
        if self._delayed_task:
            tasks_to_wait.append(self._delayed_task)
        if self._visibility_task:
            tasks_to_wait.append(self._visibility_task)
        if tasks_to_wait:
            await asyncio.gather(*tasks_to_wait, return_exceptions=True)
        self._consume_tasks.clear()
        if self._pubsub:
            await self._pubsub.close()
            self._pubsub = None
        if self._pool:
            await self._pool.disconnect()
            self._pool = None
        self._client = None
        self._connected = False
        self._stopping = False
        logger.info("Disconnected from Redis")

    def _queue_key(self, queue: str) -> str:
        return f"{self.QUEUE_PREFIX}{queue}"

    def _backup_key(self, queue: str) -> str:
        return f"{self.BACKUP_PREFIX}{queue}"

    def _visibility_key(self, queue: str) -> str:
        return f"{self.VISIBILITY_SET}{queue}"

    def _result_key(self, task_id: str) -> str:
        return f"{self.RESULT_PREFIX}{task_id}"

    def _worker_tasks_key(self, worker_id: str) -> str:
        return f"{self.WORKER_TASKS_PREFIX}{worker_id}"

    def _serialize_envelope(self, envelope: MessageEnvelope) -> bytes:
        return json.dumps(envelope.to_dict()).encode("utf-8")

    def _deserialize_envelope(self, data: bytes) -> MessageEnvelope:
        if isinstance(data, bytes):
            data = data.decode("utf-8")
        return MessageEnvelope.from_dict(json.loads(data))

    async def publish(
        self,
        queue: str,
        message: MessageEnvelope,
        priority: int = MessagePriority.NORMAL,
        eta: Optional[float] = None,
    ) -> str:
        await self._ensure_connected()
        message.generate_delivery_tag()
        message.queue = queue
        effective_eta = eta or message.eta
        if effective_eta and effective_eta > time.time():
            serialized = self._serialize_envelope(message)
            async with self._client.pipeline(transaction=True) as pipe:
                pipe.zadd(self.DELAYED_SET, {message.task_id: effective_eta})
                pipe.hset(self.DELAYED_DATA, message.task_id, serialized)
                await pipe.execute()
            logger.debug("Scheduled task %s with ETA %s", message.task_id, effective_eta)
        else:
            queue_key = self._queue_key(queue)
            serialized = self._serialize_envelope(message)
            if priority >= MessagePriority.HIGH:
                await self._client.rpush(queue_key, serialized)
            else:
                await self._client.lpush(queue_key, serialized)
            await self._client.sadd(self.QUEUE_SET, queue)
            logger.debug("Published task %s to queue %s", message.task_id, queue)
        return message.delivery_tag

    async def consume(
        self,
        queue: str,
        callback: Callable[[MessageEnvelope], Any],
        prefetch_count: int = 1,
    ) -> None:
        await self._ensure_connected()
        queue_key = self._queue_key(queue)
        backup_key = self._backup_key(queue)

        async def _consumer_loop() -> None:
            while not self._stopping:
                try:
                    result = await self._client.brpoplpush(
                        queue_key, backup_key, timeout=1
                    )
                    if result is None:
                        continue
                    envelope = self._deserialize_envelope(result)
                    if envelope.is_expired():
                        await self._client.lrem(backup_key, 1, result)
                        logger.debug("Dropped expired task %s", envelope.task_id)
                        continue
                    envelope.generate_delivery_tag()
                    self._unacked[envelope.delivery_tag] = envelope
                    self._delivery_to_queue[envelope.delivery_tag] = queue
                    vis_key = self._visibility_key(queue)
                    await self._client.zadd(
                        vis_key,
                        {envelope.delivery_tag: time.time() + self._visibility_timeout},
                    )
                    try:
                        await callback(envelope)
                    except Exception as exc:
                        logger.error(
                            "Callback failed for task %s: %s", envelope.task_id, exc
                        )
                        await self.reject(envelope.delivery_tag, requeue=True)
                except asyncio.CancelledError:
                    break
                except Exception as exc:
                    logger.error("Consumer error on queue %s: %s", queue, exc)
                    await asyncio.sleep(1)

        consumer_task = asyncio.create_task(_consumer_loop())
        self._consume_tasks[queue] = consumer_task

    async def acknowledge(self, delivery_tag: str) -> None:
        await self._ensure_connected()
        envelope = self._unacked.pop(delivery_tag, None)
        if envelope is None:
            return
        queue = self._delivery_to_queue.pop(delivery_tag, None)
        if queue:
            backup_key = self._backup_key(queue)
            vis_key = self._visibility_key(queue)
            serialized = self._serialize_envelope(envelope)
            async with self._client.pipeline(transaction=True) as pipe:
                pipe.lrem(backup_key, 1, serialized)
                pipe.zrem(vis_key, delivery_tag)
                await pipe.execute()

    async def reject(self, delivery_tag: str, requeue: bool = True) -> None:
        await self._ensure_connected()
        envelope = self._unacked.pop(delivery_tag, None)
        if envelope is None:
            return
        queue = self._delivery_to_queue.pop(delivery_tag, None)
        if queue:
            backup_key = self._backup_key(queue)
            vis_key = self._visibility_key(queue)
            serialized = self._serialize_envelope(envelope)
            await self._client.lrem(backup_key, 1, serialized)
            await self._client.zrem(vis_key, delivery_tag)
            if requeue:
                queue_key = self._queue_key(queue)
                await self._client.lpush(queue_key, serialized)

    async def get_queue_length(self, queue: str) -> int:
        await self._ensure_connected()
        return await self._client.llen(self._queue_key(queue))

    async def purge(self, queue: str) -> int:
        await self._ensure_connected()
        queue_key = self._queue_key(queue)
        length = await self._client.llen(queue_key)
        if length > 0:
            await self._client.delete(queue_key)
        return length

    async def declare_queue(self, queue: str) -> None:
        await self._ensure_connected()
        await self._client.sadd(self.QUEUE_SET, queue)

    async def heartbeat_send(self, worker_id: str, payload: HeartbeatPayload) -> None:
        await self._ensure_connected()
        data = json.dumps(payload.to_dict())
        await self._scripts["heartbeat"](
            keys=[self.HEARTBEAT_HASH, self.HEARTBEAT_TIMESTAMPS],
            args=[worker_id, data, str(time.time())],
        )

    async def heartbeat_check(self, worker_id: str) -> Optional[HeartbeatPayload]:
        await self._ensure_connected()
        data = await self._client.hget(self.HEARTBEAT_HASH, worker_id)
        if data is None:
            return None
        if isinstance(data, bytes):
            data = data.decode("utf-8")
        return HeartbeatPayload.from_dict(json.loads(data))

    async def get_dead_workers(self, timeout: float = 60.0) -> List[str]:
        await self._ensure_connected()
        cutoff = time.time() - timeout
        dead_encoded = await self._client.zrangebyscore(
            self.HEARTBEAT_TIMESTAMPS, "-inf", str(cutoff)
        )
        dead = []
        for w in dead_encoded:
            if isinstance(w, bytes):
                dead.append(w.decode("utf-8"))
            else:
                dead.append(w)
        return dead

    async def reclaim_tasks(self, worker_id: str) -> List[MessageEnvelope]:
        await self._ensure_connected()
        worker_key = self._worker_tasks_key(worker_id)
        raw_tasks = await self._client.lrange(worker_key, 0, -1)
        reclaimed = []
        for raw in raw_tasks:
            try:
                envelope = self._deserialize_envelope(raw)
                queue = envelope.queue or self._default_queue
                queue_key = self._queue_key(queue)
                await self._client.lpush(queue_key, raw)
                reclaimed.append(envelope)
            except Exception as exc:
                logger.error("Failed to reclaim task: %s", exc)
        await self._client.delete(worker_key)
        await self._client.hdel(self.HEARTBEAT_HASH, worker_id)
        await self._client.zrem(self.HEARTBEAT_TIMESTAMPS, worker_id)
        return reclaimed

    async def store_result(
        self, task_id: str, result: Dict[str, Any], ttl: Optional[int] = None
    ) -> None:
        await self._ensure_connected()
        key = self._result_key(task_id)
        data = json.dumps(result).encode("utf-8")
        effective_ttl = ttl or self._result_ttl
        await self._client.setex(key, effective_ttl, data)

    async def get_result(self, task_id: str) -> Optional[Dict[str, Any]]:
        await self._ensure_connected()
        key = self._result_key(task_id)
        data = await self._client.get(key)
        if data is None:
            return None
        if isinstance(data, bytes):
            data = data.decode("utf-8")
        return json.loads(data)

    async def delete_result(self, task_id: str) -> bool:
        await self._ensure_connected()
        key = self._result_key(task_id)
        return bool(await self._client.delete(key))

    async def get_queue_info(self, queue: str) -> QueueInfo:
        await self._ensure_connected()
        queue_key = self._queue_key(queue)
        backup_key = self._backup_key(queue)
        async with self._client.pipeline(transaction=False) as pipe:
            pipe.llen(queue_key)
            pipe.llen(backup_key)
            results = await pipe.execute()
        return QueueInfo(
            name=queue,
            length=results[0],
            unacked=results[1],
        )

    async def publish_event(self, event_type: str, data: Dict[str, Any]) -> None:
        await self._ensure_connected()
        event = json.dumps({"type": event_type, "data": data, "timestamp": time.time()})
        await self._client.publish(self.EVENT_CHANNEL, event.encode("utf-8"))

    async def subscribe_events(
        self, callback: Callable[[str, Dict[str, Any]], Any]
    ) -> None:
        await self._ensure_connected()
        self._pubsub = self._client.pubsub()
        await self._pubsub.subscribe(self.EVENT_CHANNEL)

        async def _event_loop() -> None:
            while not self._stopping:
                try:
                    message = await self._pubsub.get_message(
                        ignore_subscribe_messages=True, timeout=1.0
                    )
                    if message and message["type"] == "message":
                        data_raw = message["data"]
                        if isinstance(data_raw, bytes):
                            data_raw = data_raw.decode("utf-8")
                        event = json.loads(data_raw)
                        await callback(event["type"], event["data"])
                except asyncio.CancelledError:
                    break
                except Exception as exc:
                    logger.error("Event subscription error: %s", exc)
                    await asyncio.sleep(1)

        asyncio.create_task(_event_loop())

    async def _delayed_loop(self) -> None:
        while not self._stopping:
            try:
                now = time.time()
                task_ids = await self._client.zrangebyscore(
                    self.DELAYED_SET, "-inf", str(now), start=0, num=100
                )
                if task_ids:
                    for task_id_raw in task_ids:
                        task_id = (
                            task_id_raw.decode("utf-8")
                            if isinstance(task_id_raw, bytes)
                            else task_id_raw
                        )
                        data = await self._client.hget(self.DELAYED_DATA, task_id)
                        if data:
                            envelope = self._deserialize_envelope(data)
                            queue = envelope.queue or self._default_queue
                            queue_key = self._queue_key(queue)
                            await self._client.lpush(queue_key, data)
                            await self._client.hdel(self.DELAYED_DATA, task_id)
                        await self._client.zrem(self.DELAYED_SET, task_id)
                await asyncio.sleep(0.5)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("Delayed task loop error: %s", exc)
                await asyncio.sleep(1)

    async def _visibility_loop(self) -> None:
        while not self._stopping:
            try:
                queues = await self._client.smembers(self.QUEUE_SET)
                now = time.time()
                for queue_raw in queues:
                    queue = (
                        queue_raw.decode("utf-8")
                        if isinstance(queue_raw, bytes)
                        else queue_raw
                    )
                    vis_key = self._visibility_key(queue)
                    expired = await self._client.zrangebyscore(
                        vis_key, "-inf", str(now)
                    )
                    for tag_raw in expired:
                        tag = (
                            tag_raw.decode("utf-8")
                            if isinstance(tag_raw, bytes)
                            else tag_raw
                        )
                        envelope = self._unacked.pop(tag, None)
                        if envelope:
                            self._delivery_to_queue.pop(tag, None)
                            backup_key = self._backup_key(queue)
                            serialized = self._serialize_envelope(envelope)
                            await self._client.lrem(backup_key, 1, serialized)
                            queue_key = self._queue_key(queue)
                            await self._client.lpush(queue_key, serialized)
                            logger.warning(
                                "Requeued timed-out task %s", envelope.task_id
                            )
                        await self._client.zrem(vis_key, tag)
                await asyncio.sleep(5)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.error("Visibility loop error: %s", exc)
                await asyncio.sleep(5)

    async def get_all_queues(self) -> List[str]:
        await self._ensure_connected()
        queues_raw = await self._client.smembers(self.QUEUE_SET)
        result = []
        for q in queues_raw:
            if isinstance(q, bytes):
                result.append(q.decode("utf-8"))
            else:
                result.append(q)
        return result

    async def extend_visibility(
        self, delivery_tag: str, extension: float = 60.0
    ) -> None:
        await self._ensure_connected()
        queue = self._delivery_to_queue.get(delivery_tag)
        if queue:
            vis_key = self._visibility_key(queue)
            new_timeout = time.time() + extension
            await self._client.zadd(vis_key, {delivery_tag: new_timeout})
