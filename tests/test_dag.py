import pytest

from taskorbit.dag import DAG


class TestDAGConstruction:

    def test_add_nodes_and_edges(self):
        dag = DAG()
        dag.add_node("A")
        dag.add_node("B")
        dag.add_node("C")
        dag.add_edge("A", "B")
        dag.add_edge("B", "C")

        assert "A" in dag
        assert "B" in dag
        assert "C" in dag

    def test_add_edge_creates_nodes(self):
        dag = DAG()
        dag.add_edge("X", "Y")
        assert "X" in dag
        assert "Y" in dag

    def test_duplicate_node(self):
        dag = DAG()
        dag.add_node("A")
        dag.add_node("A")
        assert len(dag) >= 1


class TestTopologicalSort:

    def test_topological_sort_simple(self):
        dag = DAG()
        dag.add_edge("A", "B")
        dag.add_edge("B", "C")

        order = dag.topological_sort()
        assert order.index("A") < order.index("B")
        assert order.index("B") < order.index("C")

    def test_topological_sort_complex_diamond(self):
        dag = DAG()
        dag.add_edge("A", "B")
        dag.add_edge("A", "C")
        dag.add_edge("B", "D")
        dag.add_edge("C", "D")

        order = dag.topological_sort()
        assert order.index("A") < order.index("B")
        assert order.index("A") < order.index("C")
        assert order.index("B") < order.index("D")
        assert order.index("C") < order.index("D")

    def test_topological_sort_multiple_roots(self):
        dag = DAG()
        dag.add_edge("A", "C")
        dag.add_edge("B", "C")
        dag.add_edge("C", "D")

        order = dag.topological_sort()
        assert order.index("A") < order.index("C")
        assert order.index("B") < order.index("C")
        assert order.index("C") < order.index("D")

    def test_topological_sort_single_node(self):
        dag = DAG()
        dag.add_node("A")

        order = dag.topological_sort()
        assert order == ["A"]


class TestCycleDetection:

    def test_has_cycle_true(self):
        dag = DAG()
        dag.add_edge("A", "B")
        dag.add_edge("B", "C")
        dag.add_edge("C", "A")

        assert dag.has_cycle() is True

    def test_has_cycle_false(self):
        dag = DAG()
        dag.add_edge("A", "B")
        dag.add_edge("B", "C")
        dag.add_edge("A", "C")

        assert dag.has_cycle() is False

    def test_has_cycle_self_loop(self):
        dag = DAG()
        dag.add_edge("A", "A")

        assert dag.has_cycle() is True

    def test_has_cycle_empty(self):
        dag = DAG()
        assert dag.has_cycle() is False


class TestReadyTasks:

    def test_get_ready_tasks_initial(self):
        dag = DAG()
        dag.add_edge("A", "B")
        dag.add_edge("A", "C")
        dag.add_edge("B", "D")
        dag.add_edge("C", "D")

        ready = dag.get_ready_tasks()
        assert set(ready) == {"A"}

    def test_mark_complete_unlocks_dependents(self):
        dag = DAG()
        dag.add_edge("A", "B")
        dag.add_edge("A", "C")
        dag.add_edge("B", "D")
        dag.add_edge("C", "D")

        dag.mark_complete("A")
        ready = dag.get_ready_tasks()
        assert "B" in ready
        assert "C" in ready
        assert "D" not in ready

    def test_mark_complete_diamond_convergence(self):
        dag = DAG()
        dag.add_edge("A", "B")
        dag.add_edge("A", "C")
        dag.add_edge("B", "D")
        dag.add_edge("C", "D")

        dag.mark_complete("A")
        dag.mark_complete("B")
        ready = dag.get_ready_tasks()
        assert "C" in ready
        assert "D" not in ready

        dag.mark_complete("C")
        ready = dag.get_ready_tasks()
        assert "D" in ready

    def test_get_ready_tasks_all_independent(self):
        dag = DAG()
        dag.add_node("A")
        dag.add_node("B")
        dag.add_node("C")

        ready = dag.get_ready_tasks()
        assert set(ready) == {"A", "B", "C"}


class TestDAGValidation:

    def test_validate_valid(self):
        dag = DAG()
        dag.add_edge("A", "B")
        dag.add_edge("B", "C")

        assert dag.has_cycle() is False

    def test_validate_cycle_raises(self):
        dag = DAG()
        dag.add_edge("A", "B")
        dag.add_edge("B", "C")
        dag.add_edge("C", "A")

        assert dag.has_cycle() is True
        with pytest.raises(Exception):
            dag.topological_sort()
