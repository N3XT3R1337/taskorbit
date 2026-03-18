import os

import pytest

from taskorbit.config import Config
from taskorbit.exceptions import ConfigError


class TestConfigDefaults:

    def test_default_config(self, config):
        assert config.broker_url == "redis://localhost:6379/0"
        assert config.result_backend_url == "redis://localhost:6379/1"
        assert config.default_queue == "default"
        assert config.task_serializer == "json"
        assert config.result_serializer == "json"
        assert config.task_default_rate_limit is None
        assert config.task_default_retry_limit == 3
        assert config.task_default_retry_backoff is True
        assert config.task_default_retry_backoff_max == 600
        assert config.task_default_retry_jitter is True
        assert config.worker_concurrency == 4
        assert config.worker_prefetch_multiplier == 4
        assert config.worker_max_tasks_per_child is None
        assert config.worker_heartbeat_interval == 30
        assert config.worker_heartbeat_timeout == 90
        assert config.task_acks_late is False
        assert config.task_reject_on_worker_lost is False
        assert config.visibility_timeout == 3600
        assert config.result_ttl == 86400
        assert config.task_default_timeout == 300
        assert config.task_default_soft_timeout is None
        assert config.enable_utc is True
        assert config.timezone == "UTC"

    def test_config_custom_values(self):
        cfg = Config(
            broker_url="redis://custom:6380/0",
            worker_concurrency=8,
            task_default_retry_limit=5,
            worker_heartbeat_interval=15,
            worker_heartbeat_timeout=45,
        )
        assert cfg.broker_url == "redis://custom:6380/0"
        assert cfg.worker_concurrency == 8
        assert cfg.task_default_retry_limit == 5
        assert cfg.worker_heartbeat_interval == 15
        assert cfg.worker_heartbeat_timeout == 45


class TestConfigFromDict:

    def test_config_from_dict(self):
        data = {
            "broker_url": "amqp://guest:guest@rabbit:5672",
            "worker_concurrency": 16,
            "default_queue": "high-priority",
            "task_serializer": "msgpack",
            "result_serializer": "msgpack",
        }
        cfg = Config.from_dict(data)
        assert cfg.broker_url == "amqp://guest:guest@rabbit:5672"
        assert cfg.worker_concurrency == 16
        assert cfg.default_queue == "high-priority"
        assert cfg.task_serializer == "msgpack"
        assert cfg.result_serializer == "msgpack"
        assert cfg.result_ttl == 86400

    def test_config_from_dict_ignores_unknown(self):
        data = {
            "broker_url": "redis://localhost:6379/0",
            "unknown_field": "should_be_ignored",
            "another_bad_key": 42,
        }
        cfg = Config.from_dict(data)
        assert cfg.broker_url == "redis://localhost:6379/0"
        assert not hasattr(cfg, "unknown_field")


class TestConfigFromEnv:

    def test_config_from_env(self, monkeypatch):
        monkeypatch.setenv("TASKORBIT_BROKER_URL", "redis://env-host:6379/0")
        monkeypatch.setenv("TASKORBIT_WORKER_CONCURRENCY", "12")
        monkeypatch.setenv("TASKORBIT_TASK_DEFAULT_RETRY_LIMIT", "10")
        monkeypatch.setenv("TASKORBIT_TASK_DEFAULT_RETRY_BACKOFF", "false")
        monkeypatch.setenv("TASKORBIT_ENABLE_UTC", "true")

        cfg = Config.from_env()
        assert cfg.broker_url == "redis://env-host:6379/0"
        assert cfg.worker_concurrency == 12
        assert cfg.task_default_retry_limit == 10
        assert cfg.task_default_retry_backoff is False
        assert cfg.enable_utc is True

    def test_config_from_env_custom_prefix(self, monkeypatch):
        monkeypatch.setenv("MYAPP_BROKER_URL", "redis://custom:6379/0")
        cfg = Config.from_env(prefix="MYAPP_")
        assert cfg.broker_url == "redis://custom:6379/0"


class TestConfigValidation:

    def test_config_validation_worker_concurrency(self):
        with pytest.raises(ConfigError):
            Config(worker_concurrency=0)

    def test_config_validation_negative_concurrency(self):
        with pytest.raises(ConfigError):
            Config(worker_concurrency=-1)

    def test_config_validation_prefetch_multiplier(self):
        with pytest.raises(ConfigError):
            Config(worker_prefetch_multiplier=0)

    def test_config_validation_retry_limit_negative(self):
        with pytest.raises(ConfigError):
            Config(task_default_retry_limit=-1)

    def test_config_validation_backoff_max(self):
        with pytest.raises(ConfigError):
            Config(task_default_retry_backoff_max=0)

    def test_config_validation_heartbeat_interval(self):
        with pytest.raises(ConfigError):
            Config(worker_heartbeat_interval=0)

    def test_config_validation_heartbeat_timeout_must_exceed_interval(self):
        with pytest.raises(ConfigError):
            Config(worker_heartbeat_interval=30, worker_heartbeat_timeout=30)

    def test_config_validation_visibility_timeout(self):
        with pytest.raises(ConfigError):
            Config(visibility_timeout=0)

    def test_config_validation_invalid_serializer(self):
        with pytest.raises(ConfigError):
            Config(task_serializer="pickle")

    def test_config_validation_invalid_result_serializer(self):
        with pytest.raises(ConfigError):
            Config(result_serializer="yaml")


class TestConfigBrokerUrl:

    def test_config_broker_url_redis(self):
        cfg = Config(broker_url="redis://myhost:6379/2")
        assert "redis" in cfg.broker_url
        assert "myhost" in cfg.broker_url
        assert "6379" in cfg.broker_url

    def test_config_broker_url_memory(self):
        cfg = Config(broker_url="memory://localhost")
        assert cfg.broker_url == "memory://localhost"


class TestConfigMethods:

    def test_config_to_dict(self, config):
        d = config.to_dict()
        assert isinstance(d, dict)
        assert "broker_url" in d
        assert "worker_concurrency" in d
        assert "_type_map" not in d

    def test_config_get(self, config):
        assert config.get("broker_url") == "redis://localhost:6379/0"
        assert config.get("nonexistent", "fallback") == "fallback"

    def test_config_set(self, config):
        config.set("worker_concurrency", 8)
        assert config.worker_concurrency == 8

    def test_config_set_unknown_key(self, config):
        with pytest.raises(ConfigError):
            config.set("unknown_key", "value")

    def test_config_update(self, config):
        config.update({"worker_concurrency": 16, "default_queue": "updated"})
        assert config.worker_concurrency == 16
        assert config.default_queue == "updated"

    def test_config_contains(self, config):
        assert "broker_url" in config
        assert "_type_map" not in config
        assert "nonexistent" not in config

    def test_config_getitem(self, config):
        assert config["broker_url"] == "redis://localhost:6379/0"
        with pytest.raises(KeyError):
            _ = config["nonexistent"]

    def test_config_copy(self, config):
        copy = config.copy()
        assert copy.broker_url == config.broker_url
        assert copy is not config
        copy.set("worker_concurrency", 99)
        assert config.worker_concurrency != 99
