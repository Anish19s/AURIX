import logging

from ingestion.persistence.batching import execute_batches, batched


class FakeSession:
    def __init__(self, outcomes=None):
        self.outcomes = outcomes or {}
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def execute_write(self, callback, batch, *extra, timeout=None, **kwargs):
        self.calls.append((batch, timeout))
        failure = self.outcomes.get(len(self.calls))
        if failure:
            raise failure
        return [{"record": item} for item in batch]


class FakeDriver:
    def __init__(self, session):
        self._session = session

    def session(self):
        return self._session


def test_batched_honors_bounds():
    batches = list(batched(list(range(125)), 50))
    assert [len(batch) for batch in batches] == [50, 50, 25]


def test_empty_records_execute_no_transaction():
    session = FakeSession()
    saved = execute_batches(FakeDriver(session), lambda tx, batch: batch, [], "Evidence")
    assert saved == []
    assert session.calls == []


def test_partial_batch_failure_identifies_stage_and_batch():
    session = FakeSession({2: RuntimeError("database unavailable")})

    try:
        execute_batches(FakeDriver(session), lambda tx, batch: batch,
                        list(range(5)), "Entities", batch_size=2)
    except RuntimeError as exc:
        assert "Entities batch 2/3 failed" in str(exc)
    else:
        raise AssertionError("Expected batch failure")


def test_progress_logging(caplog):
    session = FakeSession()
    with caplog.at_level(logging.INFO):
        execute_batches(FakeDriver(session), lambda tx, batch: batch,
                        list(range(3)), "Claims", batch_size=2)

    text = caplog.text
    assert "Claims: starting" in text
    assert "Claims: batch 1/2 completed" in text
    assert "Claims: completed" in text
