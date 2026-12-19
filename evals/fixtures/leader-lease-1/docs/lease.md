# Leader lease

Exactly one node in the cluster should act as leader at a time. Leadership is a lease stored in
the coordination store under /cluster/leader as (holder, expires_at).

## Acquire

1. A node reads /cluster/leader.
2. If the record is absent or expires_at < now_store, the node writes (self, now_local + TTL)
   with a compare-and-swap on the revision it read.
3. If the CAS succeeds, the node believes it is leader until its local clock reaches
   expires_at.

## Renew

The leader renews every TTL / 3 with a CAS on the current revision, writing
(self, now_local + TTL). A failed renew is retried on the next period; the node keeps acting as
leader until its local clock passes the expires_at it last wrote.

## Parameters

- TTL = 9 s
- Clocks are NTP-synchronized; observed skew between nodes and the store is under 250 ms.
- Process pauses (GC, VM migration) of up to 2 s have been observed.

## Claimed property

At no time do two nodes both believe they hold the lease.
