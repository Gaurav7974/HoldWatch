# HoldWatch

**Find inventory that customers cannot buy even when the stock audit passes.** An expired reservation still counts as reserved until a worker releases it. This PostgreSQL report shows which products are affected and which to investigate first.

[SQL report](reports/expiry_backlog.sql) · [Integration tests](tests/test_expiry_backlog.py) · [Reservation lifecycle](evidence/design.md) · [20-second walkthrough](evidence/demo.mp4)

![Backlog of seven overdue units on two products](evidence/summary.png)

## What changed

This is an extension of [StockHold](https://github.com/Mzulhaq/stockhold/tree/277e2058b9bfb94437679c99c48d5a17e4ca8ca7) ([MIT](LICENSE)). StockHold provides the API, reservation transactions, audit and cleanup worker. HoldWatch adds the read-only backlog report, recovery tests and isolated PostgreSQL test schemas.

| Priority | Signal | Example from the tests |
|---|---|---|
| `check_counters` | The sum of live and overdue holds differs from the reserved counter | C has two overdue units but only one recorded as reserved. Investigate before releasing stock. |
| `stockout` | No units available and at least one overdue hold | A has five units reserved. Two are overdue and three are still in use. |
| `delayed_release` | Overdue holds, with stock still available | B has five units overdue across two holds. |

The first test recovers seven units across A and B. Repeating cleanup releases zero. The second test simulates counter drift after partial cleanup on C. These are synthetic cases, not production inventory.

## Start with the overdue units

```sql
SELECT sku, SUM(quantity) AS overdue_units
FROM sh_reservations
WHERE state = 'held' AND TO_TIMESTAMP(expires_at) <= statement_timestamp()
GROUP BY sku;
```

This answers “how many units are overdue per product?” The full report also needs **all** held units to check the stock counter. It uses `CASE` inside `SUM` so a live reservation contributes to the total but adds zero to the overdue count. Only then does it filter out products with no overdue holds.

## Run the PostgreSQL tests

Use Python 3.11+ in an activated virtual environment, from the repository root. Use a **disposable PostgreSQL database**. The test user needs permission to create schemas. Each test creates and removes its own randomly named schema. The sample assumes a local database called `holdwatch_test` and authentication via your PostgreSQL password file or local settings.

```sh
python -m pip install -r requirements.lock
python -m pip install --no-deps -e .
```

PowerShell:

```powershell
$env:TEST_DATABASE_URL = 'postgresql+psycopg://postgres@localhost:5432/holdwatch_test'
python -m pytest -q -s tests/test_expiry_backlog.py
```

Linux or macOS:

```sh
export TEST_DATABASE_URL='postgresql+psycopg://postgres@localhost:5432/holdwatch_test'
python -m pytest -q -s tests/test_expiry_backlog.py
```

Expect **two passing tests**. Run `python -m pytest -q` for the full suite. A local run with PostgreSQL 18.4 passed all 81 tests. Without the URL, the default SQLite run passed 79 and skipped both reporting tests.

Run `python scripts/demo.py` for the original SQLite demo. See the [StockHold API and design](https://github.com/Mzulhaq/stockhold/blob/277e2058b9bfb94437679c99c48d5a17e4ca8ca7/README.md) for the underlying reservation workflow.

## Use the report

Run [expiry_backlog.sql](reports/expiry_backlog.sql) in a PostgreSQL client connected to a populated StockHold schema. The query requires read access to `sh_products` and `sh_reservations`. An empty result means no overdue holds were visible at statement start. It does not certify the entire inventory or release any stock. The worker must recheck state before updating it.
