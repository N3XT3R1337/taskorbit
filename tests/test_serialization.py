import uuid
from datetime import datetime, date, timezone

import pytest

from taskorbit.serialization import (
    JsonSerializer,
    MsgpackSerializer,
    SerializerRegistry,
)
from taskorbit.exceptions import SerializationError


class TestJsonSerializer:

    def test_json_serialize_dict(self, json_serializer):
        data = {"key": "value", "number": 42, "nested": {"a": 1}}
        encoded = json_serializer.encode(data)
        assert isinstance(encoded, bytes)
        decoded = json_serializer.decode(encoded)
        assert decoded == data

    def test_json_serialize_list(self, json_serializer):
        data = [1, 2, 3, "hello", None, True, False]
        encoded = json_serializer.encode(data)
        decoded = json_serializer.decode(encoded)
        assert decoded == data

    def test_json_roundtrip(self, json_serializer):
        data = {
            "string": "hello world",
            "integer": 42,
            "float": 3.14,
            "boolean": True,
            "none": None,
            "list": [1, 2, 3],
            "nested": {"a": {"b": {"c": "deep"}}},
        }
        encoded = json_serializer.encode(data)
        decoded = json_serializer.decode(encoded)
        assert decoded == data

    def test_json_serialize_empty(self, json_serializer):
        for data in [{}, [], ""]:
            encoded = json_serializer.encode(data)
            decoded = json_serializer.decode(encoded)
            assert decoded == data

    def test_json_name_and_content_type(self, json_serializer):
        assert json_serializer.name == "json"
        assert json_serializer.content_type == "application/json"


class TestMsgpackSerializer:

    def test_msgpack_serialize_dict(self, msgpack_serializer):
        data = {"key": "value", "number": 42}
        encoded = msgpack_serializer.encode(data)
        assert isinstance(encoded, bytes)
        decoded = msgpack_serializer.decode(encoded)
        assert decoded == data

    def test_msgpack_serialize_list(self, msgpack_serializer):
        data = [1, "two", 3.0, None, True]
        encoded = msgpack_serializer.encode(data)
        decoded = msgpack_serializer.decode(encoded)
        assert decoded == data

    def test_msgpack_roundtrip_complex(self, msgpack_serializer):
        data = {
            "users": [
                {"name": "Alice", "age": 30, "active": True},
                {"name": "Bob", "age": 25, "active": False},
            ],
            "count": 2,
            "metadata": {"version": "1.0", "tags": ["a", "b", "c"]},
        }
        encoded = msgpack_serializer.encode(data)
        decoded = msgpack_serializer.decode(encoded)
        assert decoded == data

    def test_msgpack_name_and_content_type(self, msgpack_serializer):
        assert msgpack_serializer.name == "msgpack"
        assert msgpack_serializer.content_type == "application/x-msgpack"


class TestDatetimeSerialization:

    def test_json_serialize_datetime(self, json_serializer):
        dt = datetime(2025, 6, 15, 12, 30, 45, tzinfo=timezone.utc)
        data = {"timestamp": dt}
        encoded = json_serializer.encode(data)
        decoded = json_serializer.decode(encoded)
        assert decoded["timestamp"] == dt

    def test_json_serialize_date(self, json_serializer):
        d = date(2025, 6, 15)
        data = {"date_field": d}
        encoded = json_serializer.encode(data)
        decoded = json_serializer.decode(encoded)
        assert decoded["date_field"] == d

    def test_json_serialize_uuid(self, json_serializer):
        uid = uuid.uuid4()
        data = {"id": uid}
        encoded = json_serializer.encode(data)
        decoded = json_serializer.decode(encoded)
        assert decoded["id"] == uid

    def test_msgpack_serialize_datetime(self, msgpack_serializer):
        dt = datetime(2025, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
        data = {"ts": dt}
        encoded = msgpack_serializer.encode(data)
        decoded = msgpack_serializer.decode(encoded)
        assert decoded["ts"] == dt


class TestSerializerRegistry:

    def test_serializer_registry_get_json(self, serializer_registry):
        s = serializer_registry.get("json")
        assert s.name == "json"

    def test_serializer_registry_get_msgpack(self, serializer_registry):
        s = serializer_registry.get("msgpack")
        assert s.name == "msgpack"

    def test_serializer_registry_get_unknown(self, serializer_registry):
        with pytest.raises(SerializationError):
            serializer_registry.get("pickle")

    def test_serializer_registry_register_custom(self, serializer_registry):
        from taskorbit.serialization import Serializer

        class CustomSerializer(Serializer):
            @property
            def name(self):
                return "custom"

            @property
            def content_type(self):
                return "application/x-custom"

            def encode(self, data):
                return b"custom"

            def decode(self, payload):
                return "custom"

        custom = CustomSerializer()
        serializer_registry.register(custom)
        assert serializer_registry.get("custom") is custom
        assert "custom" in serializer_registry.available()

    def test_serializer_registry_default(self, serializer_registry):
        default = serializer_registry.default
        assert default.name == "json"

    def test_serializer_registry_set_default(self, serializer_registry):
        serializer_registry.default = "msgpack"
        assert serializer_registry.default.name == "msgpack"

    def test_serializer_registry_encode_decode(self, serializer_registry):
        data = {"key": "value"}
        encoded, content_type = serializer_registry.encode(data)
        assert content_type == "application/json"
        decoded = serializer_registry.decode(encoded, content_type=content_type)
        assert decoded == data

    def test_serializer_registry_by_content_type(self, serializer_registry):
        s = serializer_registry.get_by_content_type("application/json")
        assert s.name == "json"

    def test_serializer_registry_available(self, serializer_registry):
        available = serializer_registry.available()
        assert "json" in available
        assert "msgpack" in available
