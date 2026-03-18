import pytest

from taskorbit.canvas import Signature, chain, group, chord


class TestSignature:

    def test_signature_creation(self):
        sig = Signature("tasks.add", args=(1, 2), kwargs={"extra": True})
        assert sig.task_name == "tasks.add"
        assert sig.args == (1, 2)
        assert sig.kwargs == {"extra": True}

    def test_signature_clone(self):
        sig = Signature("tasks.add", args=(1, 2))
        cloned = sig.clone()
        assert cloned.task_name == sig.task_name
        assert cloned.args == sig.args
        assert cloned is not sig

    def test_signature_clone_with_modifications(self):
        sig = Signature("tasks.add", args=(1, 2))
        cloned = sig.clone(args=(3, 4))
        assert cloned.args == (3, 4)
        assert sig.args == (1, 2)

    def test_signature_immutable(self):
        sig = Signature("tasks.add", args=(1, 2), immutable=True)
        assert sig.immutable is True

    def test_signature_options(self):
        sig = Signature(
            "tasks.add",
            args=(1, 2),
            options={"queue": "high", "countdown": 10},
        )
        assert sig.options["queue"] == "high"
        assert sig.options["countdown"] == 10

    def test_signature_set(self):
        sig = Signature("tasks.add", args=(1, 2))
        updated = sig.set(queue="priority")
        assert updated.options["queue"] == "priority"


class TestChain:

    def test_chain_creation(self):
        sig1 = Signature("tasks.add", args=(1, 2))
        sig2 = Signature("tasks.multiply", args=(3,))
        sig3 = Signature("tasks.subtract", args=(1,))

        c = chain(sig1, sig2, sig3)
        assert c is not None
        assert len(c.tasks) == 3

    def test_chain_or_operator(self):
        sig1 = Signature("tasks.add", args=(1, 2))
        sig2 = Signature("tasks.multiply", args=(3,))

        c = sig1 | sig2
        assert c is not None
        assert len(c.tasks) == 2

    def test_chain_append(self):
        sig1 = Signature("tasks.add", args=(1, 2))
        sig2 = Signature("tasks.multiply", args=(3,))
        sig3 = Signature("tasks.subtract", args=(1,))

        c = sig1 | sig2 | sig3
        assert len(c.tasks) == 3

    def test_chain_empty(self):
        c = chain()
        assert len(c.tasks) == 0

    def test_chain_single(self):
        sig = Signature("tasks.add", args=(1, 2))
        c = chain(sig)
        assert len(c.tasks) == 1


class TestGroup:

    def test_group_creation(self):
        sigs = [
            Signature("tasks.add", args=(i, i))
            for i in range(5)
        ]
        g = group(*sigs)
        assert g is not None
        assert len(g.tasks) == 5

    def test_group_from_list(self):
        sigs = [
            Signature("tasks.add", args=(1, 2)),
            Signature("tasks.multiply", args=(3, 4)),
        ]
        g = group(*sigs)
        assert len(g.tasks) == 2

    def test_group_single_task(self):
        sig = Signature("tasks.add", args=(1, 2))
        g = group(sig)
        assert len(g.tasks) == 1


class TestChord:

    def test_chord_creation(self):
        header = group(
            Signature("tasks.add", args=(1, 2)),
            Signature("tasks.add", args=(3, 4)),
        )
        callback = Signature("tasks.sum")
        c = chord(header, callback)
        assert c is not None
        assert c.body is not None

    def test_chord_with_body(self):
        header = group(
            Signature("tasks.fetch", args=("url1",)),
            Signature("tasks.fetch", args=("url2",)),
        )
        body = Signature("tasks.aggregate")
        c = chord(header, body)
        assert c.body.task_name == "tasks.aggregate"
        assert len(c.header.tasks) == 2

    def test_chord_header_tasks(self):
        sigs = [Signature("tasks.process", args=(i,)) for i in range(3)]
        header = group(*sigs)
        body = Signature("tasks.combine")
        c = chord(header, body)
        assert len(c.header.tasks) == 3
