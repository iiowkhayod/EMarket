import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
import mysql_check


def test_configuration_fails_closed_and_does_not_expose_values(tmp_path, monkeypatch):
    for key in (*mysql_check.KEYS, "MARKET_MYSQL_TLS_CA"):
        monkeypatch.delenv(key, raising=False)
    p = tmp_path / ".env"
    p.write_text("MARKET_MYSQL_HOST=example\nMARKET_MYSQL_PASSWORD=secret\n", encoding="utf-8")
    with pytest.raises(ValueError) as error:
        mysql_check.config(p)
    assert "MARKET_MYSQL_USER" in str(error.value)
    assert "secret" not in str(error.value)


def test_fixed_read_only_query_closes_connection():
    statements = []
    class Cursor:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def execute(self, query): statements.append(query)
        def fetchone(self): return (1,)
    class Connection:
        closed = False
        def cursor(self): return Cursor()
        def close(self): self.closed = True
    connection = Connection()
    kwargs = {}
    def connect(**args):
        kwargs.update(args)
        return connection
    values = dict(zip(mysql_check.KEYS, ["host", "3306", "data", "reader", "password"]))
    assert mysql_check.check(values, 3306, SimpleNamespace(connect=connect))
    assert statements == ["SET TRANSACTION READ ONLY", "SELECT 1"]
    assert connection.closed and kwargs["charset"] == "utf8mb4"
    assert "ssl" not in kwargs
    assert kwargs["local_infile"] is False
