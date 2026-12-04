"""Journal tests run without a model or a Docker daemon."""
from concurrent.futures import ThreadPoolExecutor

from app.agent.event_store import EventStore


def test_restart_and_task_isolation(tmp_path):
    path = tmp_path / "journal.sqlite"
    first = EventStore(path)
    assert first.append({"task_id": "a", "event_type": "started"})["sequence"] == 1
    first.append({"task_id": "b", "event_type": "started"})
    restored = EventStore(path)
    assert restored.append({"task_id": "a", "event_type": "done"})["sequence"] == 2
    assert [e["sequence"] for e in restored.history("a", 1)] == [2]
    assert [e["task_id"] for e in restored.history("b")] == ["b"]


def test_concurrent_append_allocates_unique_cursors(tmp_path):
    store = EventStore(tmp_path / "journal.sqlite")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda i: store.append({"task_id": "a", "value": i}), range(24)))
    assert sorted(r["sequence"] for r in results) == list(range(1, 25))
    assert len(store.history("a")) == 24


def test_event_store_preserves_event_payload(tmp_path):
    journal = EventStore(tmp_path / "journal.sqlite")
    event = journal.append({"task_id": "t", "payload": {"message": "中文日志"}})
    assert EventStore(journal.path).history("t") == [event]
