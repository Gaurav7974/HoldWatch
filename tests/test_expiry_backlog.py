from pathlib import Path

import pytest


@pytest.fixture
def report(db):
    if db.engine.dialect.name != "postgresql":
        pytest.skip("PostgreSQL reporting query")
    sql = (Path(__file__).parents[1] / "reports" / "expiry_backlog.sql").read_text()

    def snapshot():
        with db.engine.connect() as conn:
            return conn.exec_driver_sql(sql).mappings().all()

    return snapshot


@pytest.fixture
def now(db):
    with db.engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT current_schema()").scalar_one().startswith("holdwatch_")
        return conn.exec_driver_sql("SELECT floor(extract(epoch FROM now()))::bigint").scalar_one()


def test_expiry_backlog(db, report, now):
    db.clock = lambda conn: now - 60
    db.create_product("A", 5)
    db.create_product("B", 10)
    db.reserve("A", 2, 60, "first")
    db.reserve("A", 2, 60, "first")
    db.reserve("A", 3, 3600, "live")
    db.reserve("B", 4, 10, "older")
    db.reserve("B", 1, 20, "newer")
    db.clock = lambda conn: now
    assert db.audit()["ok"]
    rows = report()
    for r in rows:
        print(f"{r['sku']}: {r['overdue_units']} units overdue / {r['priority']}")
    assert [(r["sku"], r["priority"], r["overdue_holds"], r["overdue_units"]) for r in rows] == [
        ("A", "stockout", 1, 2),
        ("B", "delayed_release", 2, 5),
    ]
    assert db.expire()["released_units"] == 7
    assert not report()
    product = db.get_product("A")
    assert product["available"] == 2
    assert product["reserved"] == 3
    assert db.expire()["released_units"] == 0
    assert db.audit()["ok"]
    print("Released 7 units; 3 live units retained; second sweep released 0.")


def test_partial_cleanup_and_counter_drift(db, report, now):
    db.clock = lambda conn: 100
    db.create_product("C", 12)
    db.reserve("C", 3, 10, "first")
    db.reserve("C", 2, 20, "second")
    db.clock = lambda conn: 200
    assert db.expire(limit=1)["released_units"] == 3
    assert report()[0]["overdue_units"] == 2
    with db.engine.begin() as conn:
        conn.exec_driver_sql("UPDATE sh_products SET reserved=1, available=11 WHERE sku='C'")
    assert report()[0]["priority"] == "check_counters"
    assert not db.audit()["ok"]

    db.clock = lambda conn: now
    db.reserve("C", 3, 3600, "live")
    row = report()[0]
    assert (row["reserved"], row["overdue_units"], row["priority"]) == (4, 2, "check_counters")
