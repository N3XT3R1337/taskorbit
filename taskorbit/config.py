import json
import os
from dataclasses import dataclass, field, fields, asdict
from pathlib import Path
from typing import Any, Optional

from taskorbit.exceptions import ConfigError


@dataclass
class Config:
    broker_url: str = "redis://localhost:6379/0"
    result_backend_url: str = "redis://localhost:6379/1"
    default_queue: str = "default"
    task_serializer: str = "json"
    result_serializer: str = "json"
    task_default_rate_limit: Optional[str] = None
    task_default_retry_limit: int = 3
    task_default_retry_backoff: bool = True
    task_default_retry_backoff_max: int = 600
    task_default_retry_jitter: bool = True
    worker_concurrency: int = 4
    worker_prefetch_multiplier: int = 4
    worker_max_tasks_per_child: Optional[int] = None
    worker_heartbeat_interval: int = 30
    worker_heartbeat_timeout: int = 90
    task_acks_late: bool = False
    task_reject_on_worker_lost: bool = False
    visibility_timeout: int = 3600
    result_ttl: int = 86400
    task_default_timeout: int = 300
    task_default_soft_timeout: Optional[int] = None
    enable_utc: bool = True
    timezone: str = "UTC"

    _type_map: dict = field(default_factory=dict, init=False, repr=False)

    def __post_init__(self):
        self._type_map = {}
        for f in fields(self):
            if f.name.startswith("_"):
                continue
            self._type_map[f.name] = f.type
        self._validate()

    def _validate(self):
        if self.worker_concurrency < 1:
            raise ConfigError(
                key="worker_concurrency",
                value=self.worker_concurrency,
                expected_type=int,
                message="worker_concurrency must be >= 1",
            )
        if self.worker_prefetch_multiplier < 1:
            raise ConfigError(
                key="worker_prefetch_multiplier",
                value=self.worker_prefetch_multiplier,
                expected_type=int,
                message="worker_prefetch_multiplier must be >= 1",
            )
        if self.task_default_retry_limit < 0:
            raise ConfigError(
                key="task_default_retry_limit",
                value=self.task_default_retry_limit,
                expected_type=int,
                message="task_default_retry_limit must be >= 0",
            )
        if self.task_default_retry_backoff_max < 1:
            raise ConfigError(
                key="task_default_retry_backoff_max",
                value=self.task_default_retry_backoff_max,
                expected_type=int,
                message="task_default_retry_backoff_max must be >= 1",
            )
        if self.worker_heartbeat_interval < 1:
            raise ConfigError(
                key="worker_heartbeat_interval",
                value=self.worker_heartbeat_interval,
                expected_type=int,
                message="worker_heartbeat_interval must be >= 1",
            )
        if self.worker_heartbeat_timeout <= self.worker_heartbeat_interval:
            raise ConfigError(
                key="worker_heartbeat_timeout",
                value=self.worker_heartbeat_timeout,
                message="worker_heartbeat_timeout must be > worker_heartbeat_interval",
            )
        if self.visibility_timeout < 1:
            raise ConfigError(
                key="visibility_timeout",
                value=self.visibility_timeout,
                expected_type=int,
                message="visibility_timeout must be >= 1",
            )
        if self.task_serializer not in ("json", "msgpack"):
            raise ConfigError(
                key="task_serializer",
                value=self.task_serializer,
                message="task_serializer must be 'json' or 'msgpack'",
            )
        if self.result_serializer not in ("json", "msgpack"):
            raise ConfigError(
                key="result_serializer",
                value=self.result_serializer,
                message="result_serializer must be 'json' or 'msgpack'",
            )

    def get(self, key: str, default: Any = None) -> Any:
        return getattr(self, key, default)

    def set(self, key: str, value: Any) -> None:
        if not hasattr(self, key) or key.startswith("_"):
            raise ConfigError(key=key, message=f"Unknown configuration key: {key}")
        setattr(self, key, value)
        self._validate()

    def update(self, mapping: dict) -> None:
        for key, value in mapping.items():
            if hasattr(self, key) and not key.startswith("_"):
                setattr(self, key, value)
        self._validate()

    def to_dict(self) -> dict:
        result = {}
        for f in fields(self):
            if f.name.startswith("_"):
                continue
            result[f.name] = getattr(self, f.name)
        return result

    @classmethod
    def from_env(cls, prefix: str = "TASKORBIT_") -> "Config":
        kwargs = {}
        field_types = {f.name: f for f in fields(cls) if not f.name.startswith("_")}
        for name, f in field_types.items():
            env_key = prefix + name.upper()
            env_val = os.environ.get(env_key)
            if env_val is not None:
                kwargs[name] = cls._coerce_value(name, env_val, f.type)
        return cls(**kwargs)

    @classmethod
    def from_dict(cls, data: dict) -> "Config":
        valid_fields = {f.name for f in fields(cls) if not f.name.startswith("_")}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)

    @classmethod
    def from_file(cls, path: str) -> "Config":
        file_path = Path(path)
        if not file_path.exists():
            raise ConfigError(
                key="path",
                value=path,
                message=f"Configuration file not found: {path}",
            )
        suffix = file_path.suffix.lower()
        if suffix == ".json":
            with open(file_path, "r") as fp:
                data = json.load(fp)
        elif suffix in (".yaml", ".yml"):
            try:
                import yaml
            except ImportError:
                raise ConfigError(
                    message="PyYAML is required to load YAML config files"
                )
            with open(file_path, "r") as fp:
                data = yaml.safe_load(fp)
        elif suffix == ".toml":
            try:
                import tomllib
            except ImportError:
                try:
                    import tomli as tomllib
                except ImportError:
                    raise ConfigError(
                        message="tomllib/tomli is required to load TOML config files"
                    )
            with open(file_path, "rb") as fp:
                data = tomllib.load(fp)
        else:
            raise ConfigError(
                key="path",
                value=path,
                message=f"Unsupported config file format: {suffix}",
            )
        return cls.from_dict(data)

    @staticmethod
    def _coerce_value(name: str, value: str, type_hint: str) -> Any:
        if "bool" in str(type_hint):
            return value.lower() in ("true", "1", "yes")
        if "int" in str(type_hint):
            if value.lower() in ("none", "null", ""):
                return None
            try:
                return int(value)
            except ValueError:
                raise ConfigError(
                    key=name,
                    value=value,
                    message=f"Cannot convert {value!r} to int for {name}",
                )
        return value

    def __contains__(self, key: str) -> bool:
        return hasattr(self, key) and not key.startswith("_")

    def __getitem__(self, key: str) -> Any:
        if key.startswith("_") or not hasattr(self, key):
            raise KeyError(key)
        return getattr(self, key)

    def __setitem__(self, key: str, value: Any) -> None:
        self.set(key, value)

    def copy(self) -> "Config":
        return Config.from_dict(self.to_dict())
