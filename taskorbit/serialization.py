import json
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, date, timezone
from typing import Any, Optional, Type

from taskorbit.exceptions import SerializationError


class Serializer(ABC):

    @property
    @abstractmethod
    def name(self) -> str:
        ...

    @property
    @abstractmethod
    def content_type(self) -> str:
        ...

    @abstractmethod
    def encode(self, data: Any) -> bytes:
        ...

    @abstractmethod
    def decode(self, payload: bytes) -> Any:
        ...

    def _prepare_value(self, obj: Any) -> Any:
        if isinstance(obj, datetime):
            return {"__datetime__": True, "value": obj.isoformat()}
        if isinstance(obj, date):
            return {"__date__": True, "value": obj.isoformat()}
        if isinstance(obj, uuid.UUID):
            return {"__uuid__": True, "value": str(obj)}
        if isinstance(obj, bytes):
            return {"__bytes__": True, "value": obj.hex()}
        if isinstance(obj, set):
            return {"__set__": True, "value": list(obj)}
        if isinstance(obj, frozenset):
            return {"__frozenset__": True, "value": list(obj)}
        if isinstance(obj, tuple):
            return {"__tuple__": True, "value": list(obj)}
        if isinstance(obj, dict):
            return {k: self._prepare_value(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [self._prepare_value(v) for v in obj]
        return obj

    def _restore_value(self, obj: Any) -> Any:
        if isinstance(obj, dict):
            if obj.get("__datetime__"):
                return datetime.fromisoformat(obj["value"])
            if obj.get("__date__"):
                return date.fromisoformat(obj["value"])
            if obj.get("__uuid__"):
                return uuid.UUID(obj["value"])
            if obj.get("__bytes__"):
                return bytes.fromhex(obj["value"])
            if obj.get("__set__"):
                return set(self._restore_value(v) for v in obj["value"])
            if obj.get("__frozenset__"):
                return frozenset(self._restore_value(v) for v in obj["value"])
            if obj.get("__tuple__"):
                return tuple(self._restore_value(v) for v in obj["value"])
            return {k: self._restore_value(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self._restore_value(v) for v in obj]
        return obj


class JsonSerializer(Serializer):

    @property
    def name(self) -> str:
        return "json"

    @property
    def content_type(self) -> str:
        return "application/json"

    def encode(self, data: Any) -> bytes:
        try:
            prepared = self._prepare_value(data)
            return json.dumps(prepared, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        except (TypeError, ValueError, OverflowError) as exc:
            raise SerializationError(
                message=f"JSON encode error: {exc}",
                serializer_name=self.name,
                original_exception=exc,
            )

    def decode(self, payload: bytes) -> Any:
        try:
            raw = json.loads(payload.decode("utf-8"))
            return self._restore_value(raw)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            raise SerializationError(
                message=f"JSON decode error: {exc}",
                serializer_name=self.name,
                original_exception=exc,
            )


class MsgpackSerializer(Serializer):

    @property
    def name(self) -> str:
        return "msgpack"

    @property
    def content_type(self) -> str:
        return "application/x-msgpack"

    def _get_msgpack(self):
        try:
            import msgpack
            return msgpack
        except ImportError:
            raise SerializationError(
                message="msgpack-python is required for msgpack serialization",
                serializer_name=self.name,
            )

    def _default_encoder(self, obj: Any) -> Any:
        if isinstance(obj, datetime):
            return {b"__datetime__": True, b"value": obj.isoformat().encode("utf-8")}
        if isinstance(obj, date):
            return {b"__date__": True, b"value": obj.isoformat().encode("utf-8")}
        if isinstance(obj, uuid.UUID):
            return {b"__uuid__": True, b"value": str(obj).encode("utf-8")}
        if isinstance(obj, set):
            return {b"__set__": True, b"value": list(obj)}
        if isinstance(obj, frozenset):
            return {b"__frozenset__": True, b"value": list(obj)}
        raise TypeError(f"Object of type {type(obj)} is not msgpack serializable")

    def _object_hook(self, obj: dict) -> Any:
        if obj.get(b"__datetime__") or obj.get("__datetime__"):
            val = obj.get(b"value", obj.get("value", b""))
            if isinstance(val, bytes):
                val = val.decode("utf-8")
            return datetime.fromisoformat(val)
        if obj.get(b"__date__") or obj.get("__date__"):
            val = obj.get(b"value", obj.get("value", b""))
            if isinstance(val, bytes):
                val = val.decode("utf-8")
            return date.fromisoformat(val)
        if obj.get(b"__uuid__") or obj.get("__uuid__"):
            val = obj.get(b"value", obj.get("value", b""))
            if isinstance(val, bytes):
                val = val.decode("utf-8")
            return uuid.UUID(val)
        if obj.get(b"__set__") or obj.get("__set__"):
            val = obj.get(b"value", obj.get("value", []))
            return set(val)
        if obj.get(b"__frozenset__") or obj.get("__frozenset__"):
            val = obj.get(b"value", obj.get("value", []))
            return frozenset(val)
        return obj

    def encode(self, data: Any) -> bytes:
        msgpack = self._get_msgpack()
        try:
            return msgpack.packb(data, default=self._default_encoder, use_bin_type=True)
        except (TypeError, ValueError, OverflowError) as exc:
            raise SerializationError(
                message=f"Msgpack encode error: {exc}",
                serializer_name=self.name,
                original_exception=exc,
            )

    def decode(self, payload: bytes) -> Any:
        msgpack = self._get_msgpack()
        try:
            return msgpack.unpackb(
                payload,
                object_hook=self._object_hook,
                raw=False,
            )
        except (msgpack.exceptions.UnpackException, ValueError) as exc:
            raise SerializationError(
                message=f"Msgpack decode error: {exc}",
                serializer_name=self.name,
                original_exception=exc,
            )


class SerializerRegistry:

    def __init__(self):
        self._serializers: dict[str, Serializer] = {}
        self._content_type_map: dict[str, Serializer] = {}
        self._default: Optional[str] = None
        self._register_builtins()

    def _register_builtins(self):
        self.register(JsonSerializer())
        self.register(MsgpackSerializer())
        self._default = "json"

    def register(self, serializer: Serializer) -> None:
        self._serializers[serializer.name] = serializer
        self._content_type_map[serializer.content_type] = serializer

    def unregister(self, name: str) -> None:
        serializer = self._serializers.pop(name, None)
        if serializer:
            self._content_type_map.pop(serializer.content_type, None)
        if self._default == name:
            self._default = None

    def get(self, name: str) -> Serializer:
        serializer = self._serializers.get(name)
        if serializer is None:
            raise SerializationError(
                message=f"No serializer registered with name {name!r}",
                serializer_name=name,
            )
        return serializer

    def get_by_content_type(self, content_type: str) -> Serializer:
        serializer = self._content_type_map.get(content_type)
        if serializer is None:
            raise SerializationError(
                message=f"No serializer for content type {content_type!r}",
            )
        return serializer

    @property
    def default(self) -> Serializer:
        if self._default is None:
            raise SerializationError(message="No default serializer set")
        return self.get(self._default)

    @default.setter
    def default(self, name: str) -> None:
        if name not in self._serializers:
            raise SerializationError(
                message=f"Cannot set default: {name!r} not registered",
                serializer_name=name,
            )
        self._default = name

    def available(self) -> list[str]:
        return list(self._serializers.keys())

    def encode(self, data: Any, serializer: Optional[str] = None) -> tuple[bytes, str]:
        s = self.get(serializer) if serializer else self.default
        return s.encode(data), s.content_type

    def decode(self, payload: bytes, content_type: Optional[str] = None, serializer: Optional[str] = None) -> Any:
        if serializer:
            s = self.get(serializer)
        elif content_type:
            s = self.get_by_content_type(content_type)
        else:
            s = self.default
        return s.decode(payload)


registry = SerializerRegistry()
