import uuid
from typing import Any, Callable, Iterator, Optional, Sequence

from taskorbit.task import Signature


class ChainResult:

    def __init__(self, task_ids: list[str], backend: Optional[Any] = None):
        self.task_ids = task_ids
        self._backend = backend
        self._parent = None

    @property
    def id(self) -> str:
        if self.task_ids:
            return self.task_ids[-1]
        return ""

    def get(self, timeout: Optional[float] = None, propagate: bool = True) -> Any:
        if self._backend is None:
            from taskorbit.result import AsyncResult
            return AsyncResult(task_id=self.id).get(timeout=timeout, propagate=propagate)
        from taskorbit.result import AsyncResult
        ar = AsyncResult(task_id=self.id, backend=self._backend)
        return ar.get(timeout=timeout, propagate=propagate)

    def ready(self) -> bool:
        if not self.task_ids:
            return True
        from taskorbit.result import AsyncResult
        ar = AsyncResult(task_id=self.id, backend=self._backend)
        return ar.ready()

    def successful(self) -> bool:
        if not self.task_ids:
            return True
        from taskorbit.result import AsyncResult
        ar = AsyncResult(task_id=self.id, backend=self._backend)
        return ar.successful()

    def __repr__(self) -> str:
        return f"ChainResult(tasks={len(self.task_ids)})"


class GroupResult:

    def __init__(self, group_id: str, results: list, backend: Optional[Any] = None):
        self.group_id = group_id
        self.results = results
        self._backend = backend

    @property
    def id(self) -> str:
        return self.group_id

    def get(self, timeout: Optional[float] = None, propagate: bool = True) -> list[Any]:
        output = []
        for r in self.results:
            if hasattr(r, "get"):
                output.append(r.get(timeout=timeout, propagate=propagate))
            else:
                output.append(r)
        return output

    def ready(self) -> bool:
        return all(
            r.ready() if hasattr(r, "ready") else True
            for r in self.results
        )

    def successful(self) -> bool:
        return all(
            r.successful() if hasattr(r, "successful") else True
            for r in self.results
        )

    def failed(self) -> bool:
        return any(
            r.failed() if hasattr(r, "failed") else False
            for r in self.results
        )

    def completed_count(self) -> int:
        return sum(
            1 for r in self.results
            if (r.ready() if hasattr(r, "ready") else True)
        )

    def join(self, timeout: Optional[float] = None, propagate: bool = True) -> list[Any]:
        return self.get(timeout=timeout, propagate=propagate)

    def __len__(self) -> int:
        return len(self.results)

    def __iter__(self) -> Iterator:
        return iter(self.results)

    def __getitem__(self, index: int):
        return self.results[index]

    def __repr__(self) -> str:
        return f"GroupResult(group_id={self.group_id!r}, tasks={len(self.results)})"


class ChordResult:

    def __init__(
        self,
        group_result: GroupResult,
        callback_result: Any,
        backend: Optional[Any] = None,
    ):
        self.group_result = group_result
        self.callback_result = callback_result
        self._backend = backend

    @property
    def id(self) -> str:
        if hasattr(self.callback_result, "task_id"):
            return self.callback_result.task_id
        return ""

    def get(self, timeout: Optional[float] = None, propagate: bool = True) -> Any:
        if hasattr(self.callback_result, "get"):
            return self.callback_result.get(timeout=timeout, propagate=propagate)
        return self.callback_result

    def ready(self) -> bool:
        if hasattr(self.callback_result, "ready"):
            return self.callback_result.ready()
        return True

    def successful(self) -> bool:
        if hasattr(self.callback_result, "successful"):
            return self.callback_result.successful()
        return True

    def __repr__(self) -> str:
        return f"ChordResult(group={self.group_result!r})"


class chain:

    def __init__(self, *tasks: Signature):
        self.tasks = list(tasks)

    def apply_async(self, args: Optional[tuple] = None, kwargs: Optional[dict] = None, **options) -> ChainResult:
        if not self.tasks:
            return ChainResult(task_ids=[])

        task_ids = []
        first_sig = self.tasks[0]
        effective_args = args if args is not None else first_sig.args
        effective_kwargs = dict(first_sig.kwargs)
        if kwargs:
            effective_kwargs.update(kwargs)

        for i, sig in enumerate(self.tasks):
            if i == 0:
                current_sig = sig.clone(args=effective_args, kwargs=effective_kwargs)
            else:
                if not sig.immutable:
                    current_sig = sig.clone()
                else:
                    current_sig = sig.clone()
            if i < len(self.tasks) - 1:
                next_sig = self.tasks[i + 1]
                current_sig.link(next_sig)
            result = current_sig.apply_async(**options)
            tid = result.task_id if hasattr(result, "task_id") else current_sig.task_id
            task_ids.append(tid)

        return ChainResult(task_ids=task_ids)

    def delay(self, *args, **kwargs) -> ChainResult:
        return self.apply_async(args=args, kwargs=kwargs)

    def clone(self) -> "chain":
        return chain(*[sig.clone() for sig in self.tasks])

    def set(self, **options) -> "chain":
        for sig in self.tasks:
            sig.set(**options)
        return self

    def freeze(self) -> "chain":
        for sig in self.tasks:
            sig.freeze()
        return self

    def append(self, sig: Signature) -> "chain":
        self.tasks.append(sig)
        return self

    def prepend(self, sig: Signature) -> "chain":
        self.tasks.insert(0, sig)
        return self

    def __or__(self, other) -> "chain":
        if isinstance(other, Signature):
            return chain(*self.tasks, other)
        if isinstance(other, chain):
            return chain(*self.tasks, *other.tasks)
        return NotImplemented

    def __len__(self) -> int:
        return len(self.tasks)

    def __iter__(self) -> Iterator[Signature]:
        return iter(self.tasks)

    def __getitem__(self, index: int) -> Signature:
        return self.tasks[index]

    def __call__(self, *args, **kwargs) -> ChainResult:
        return self.apply_async(args=args, kwargs=kwargs)

    def __repr__(self) -> str:
        task_names = [sig.task_name for sig in self.tasks]
        return f"chain({' | '.join(task_names)})"

    def as_dict(self) -> dict:
        return {
            "type": "chain",
            "tasks": [sig.as_dict() for sig in self.tasks],
        }

    @classmethod
    def from_dict(cls, data: dict, app: Optional[Any] = None) -> "chain":
        tasks = [Signature.from_dict(t, app=app) for t in data.get("tasks", [])]
        return cls(*tasks)


class group:

    def __init__(self, *tasks: Signature):
        if len(tasks) == 1 and isinstance(tasks[0], (list, tuple)):
            self.tasks = list(tasks[0])
        else:
            self.tasks = list(tasks)
        self.group_id = str(uuid.uuid4())

    def apply_async(self, args: Optional[tuple] = None, kwargs: Optional[dict] = None, **options) -> GroupResult:
        results = []
        for sig in self.tasks:
            effective_args = args if args is not None and not sig.immutable else sig.args
            effective_kwargs = dict(sig.kwargs)
            if kwargs and not sig.immutable:
                effective_kwargs.update(kwargs)
            result = sig.apply_async(args=effective_args, kwargs=effective_kwargs, **options)
            results.append(result)
        return GroupResult(group_id=self.group_id, results=results)

    def delay(self, *args, **kwargs) -> GroupResult:
        return self.apply_async(args=args, kwargs=kwargs)

    def clone(self) -> "group":
        g = group(*[sig.clone() for sig in self.tasks])
        return g

    def set(self, **options) -> "group":
        for sig in self.tasks:
            sig.set(**options)
        return self

    def freeze(self) -> "group":
        for sig in self.tasks:
            sig.freeze()
        return self

    def skew(self, start: float = 1.0, stop: Optional[float] = None, step: float = 1.0) -> "group":
        countdown = start
        for sig in self.tasks:
            sig.set(countdown=countdown)
            countdown += step
            if stop is not None and countdown > stop:
                countdown = stop
        return self

    def __or__(self, other) -> Any:
        if isinstance(other, Signature):
            return chord(self, other)
        if isinstance(other, chain):
            return chain(self, *other.tasks)
        return NotImplemented

    def __len__(self) -> int:
        return len(self.tasks)

    def __iter__(self) -> Iterator[Signature]:
        return iter(self.tasks)

    def __getitem__(self, index: int) -> Signature:
        return self.tasks[index]

    def __call__(self, *args, **kwargs) -> GroupResult:
        return self.apply_async(args=args, kwargs=kwargs)

    def __repr__(self) -> str:
        task_names = [sig.task_name for sig in self.tasks]
        return f"group({', '.join(task_names)})"

    def as_dict(self) -> dict:
        return {
            "type": "group",
            "group_id": self.group_id,
            "tasks": [sig.as_dict() for sig in self.tasks],
        }

    @classmethod
    def from_dict(cls, data: dict, app: Optional[Any] = None) -> "group":
        tasks = [Signature.from_dict(t, app=app) for t in data.get("tasks", [])]
        g = cls(*tasks)
        g.group_id = data.get("group_id", g.group_id)
        return g


class chord:

    def __init__(self, header: group, body: Signature):
        if isinstance(header, (list, tuple)):
            self.header = group(*header)
        elif isinstance(header, group):
            self.header = header
        else:
            self.header = group(header)
        self.body = body
        self.chord_id = str(uuid.uuid4())

    def apply_async(self, args: Optional[tuple] = None, kwargs: Optional[dict] = None, **options) -> ChordResult:
        group_result = self.header.apply_async(args=args, kwargs=kwargs, **options)
        callback_result = self.body.apply_async(**options)
        return ChordResult(
            group_result=group_result,
            callback_result=callback_result,
        )

    def delay(self, *args, **kwargs) -> ChordResult:
        return self.apply_async(args=args, kwargs=kwargs)

    def clone(self) -> "chord":
        return chord(
            header=self.header.clone(),
            body=self.body.clone(),
        )

    def set(self, **options) -> "chord":
        self.header.set(**options)
        self.body.set(**options)
        return self

    def freeze(self) -> "chord":
        self.header.freeze()
        self.body.freeze()
        return self

    def __call__(self, *args, **kwargs) -> ChordResult:
        return self.apply_async(args=args, kwargs=kwargs)

    def __repr__(self) -> str:
        return f"chord({self.header!r}, {self.body!r})"

    def as_dict(self) -> dict:
        return {
            "type": "chord",
            "chord_id": self.chord_id,
            "header": self.header.as_dict(),
            "body": self.body.as_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict, app: Optional[Any] = None) -> "chord":
        header = group.from_dict(data["header"], app=app)
        body = Signature.from_dict(data["body"], app=app)
        c = cls(header=header, body=body)
        c.chord_id = data.get("chord_id", c.chord_id)
        return c


class chunks:

    def __init__(self, task_sig: Signature, it: Sequence, n: int):
        self.task_sig = task_sig
        self.it = list(it)
        self.n = n

    def _get_chunks(self) -> list[list]:
        result = []
        for i in range(0, len(self.it), self.n):
            result.append(self.it[i:i + self.n])
        return result

    def group(self) -> group:
        from taskorbit.canvas import group as group_cls
        sigs = []
        for chunk_items in self._get_chunks():
            sig = self.task_sig.clone(args=(chunk_items,))
            sigs.append(sig)
        return group_cls(*sigs)

    def apply_async(self, **options) -> GroupResult:
        return self.group().apply_async(**options)

    def delay(self) -> GroupResult:
        return self.apply_async()

    def __len__(self) -> int:
        return len(self._get_chunks())

    def __iter__(self) -> Iterator[list]:
        return iter(self._get_chunks())

    def __repr__(self) -> str:
        return f"chunks({self.task_sig.task_name!r}, n={self.n})"


class Starmap:

    def __init__(self, task_sig: Signature, it: Sequence):
        self.task_sig = task_sig
        self.it = list(it)

    def group(self) -> group:
        from taskorbit.canvas import group as group_cls
        sigs = []
        for item_args in self.it:
            if isinstance(item_args, dict):
                sig = self.task_sig.clone(kwargs=item_args)
            elif isinstance(item_args, (list, tuple)):
                sig = self.task_sig.clone(args=tuple(item_args))
            else:
                sig = self.task_sig.clone(args=(item_args,))
            sigs.append(sig)
        return group_cls(*sigs)

    def apply_async(self, **options) -> GroupResult:
        return self.group().apply_async(**options)

    def delay(self) -> GroupResult:
        return self.apply_async()

    def __len__(self) -> int:
        return len(self.it)

    def __iter__(self) -> Iterator:
        return iter(self.it)

    def __repr__(self) -> str:
        return f"Starmap({self.task_sig.task_name!r}, items={len(self.it)})"
