"""run_sweep behaviour against a fake connection: no database, no network."""

import importlib

# pipeline.core re-exports the function under the module name, so fetch the
# module itself from the import system.
status_sweep = importlib.import_module("pipeline.core.status_sweep")


class FakeCursor:
    def __init__(self, rows):
        self._rows = rows
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((query, params))

    def fetchall(self):
        return self._rows

    @property
    def rowcount(self):
        return 0

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeConnection:
    def __init__(self, rows):
        self.cursor_obj = FakeCursor(rows)

    def cursor(self, **kwargs):
        return self.cursor_obj

    def commit(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _row(**overrides):
    row = {
        "id": "h1",
        "registrationClose": "2099-01-01",
        "registrationOpen": None,
        "status": "OPEN",
        "applyUrl": "https://dead.example/apply",
        "urlHealthFails": 6,
    }
    row.update(overrides)
    return row


def _url_fail_updates(connection):
    return [
        params
        for query, params in connection.cursor_obj.executed
        if params and "urlHealthFails" in query
    ]


def test_seventh_url_failure_closes_a_row_whose_dates_did_not_change(monkeypatch):
    connection = FakeConnection([_row()])
    monkeypatch.setattr(status_sweep, "get_connection", lambda: connection)
    monkeypatch.setattr(status_sweep, "_check_url_health", lambda url: False)

    summary = status_sweep.run_sweep(None)

    updates = _url_fail_updates(connection)
    assert updates, "expected the failing URL to be recorded"
    assert "CLOSED" in updates[-1], updates[-1]
    assert summary["closed"] == 1


def test_url_failure_below_the_threshold_only_counts_the_failure(monkeypatch):
    connection = FakeConnection([_row(urlHealthFails=3)])
    monkeypatch.setattr(status_sweep, "get_connection", lambda: connection)
    monkeypatch.setattr(status_sweep, "_check_url_health", lambda url: False)

    summary = status_sweep.run_sweep(None)

    updates = _url_fail_updates(connection)
    assert updates[-1] == [4, "h1"], updates[-1]
    assert summary["closed"] == 0
