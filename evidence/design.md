# When the counters agree but stock is unavailable

```mermaid
stateDiagram-v2
    [*] --> Held: reserve
    Held --> Confirmed: purchase before deadline
    Held --> Cancelled: cancel before deadline
    Held --> Overdue: deadline reached
    Overdue --> Expired: cleanup or late transition
    note right of Overdue
        Still stored as held.
        The report flags this interval.
    end note
```

`sh_products` keeps counters per SKU. `sh_reservations` records quantities, expiry seconds and state. `sh_audit_events` records transitions. The [report](../reports/expiry_backlog.sql) totals all held units per SKU but shows only SKUs with overdue holds. Only overdue holds contribute to the backlog count and quantity. Joining audit events too would risk counting one hold several times.

### Two operations compete

```mermaid
sequenceDiagram
    participant Buyer
    participant Store
    participant Worker
    Buyer->>Store: Reserve with request key K
    Store-->>Buyer: Hold created
    Buyer->>Store: Retry K
    Store-->>Buyer: Existing reservation
    Worker->>Store: Find overdue IDs
    Buyer->>Store: Attempt late confirmation
    Store-->>Buyer: Expired, release units
    Worker->>Store: Lock and recheck ID
    Store-->>Worker: Already terminal, skip
```

This sequence illustrates one possible ordering. The worker rechecks each candidate inside a transaction. The read-only report is not a release instruction.

### Local test evidence

```text
A: 2 units overdue / stockout
B: 5 units overdue / delayed_release
Released 7 units; 3 live units retained; second sweep released 0.
9 passed in 6.74s
```

In the [second test](../tests/test_expiry_backlog.py), a single-item sweep removes the oldest hold first. The test changes the reserved counter from two to one while preserving total stock. Adding a live hold for three units brings the counter to four, but five units are held: two overdue and three live.

Any mismatch between total held units and `reserved` gets `check_counters` and sorts ahead of other priorities. Investigate before releasing stock. Run the upstream audit to check SKUs without overdue holds.
