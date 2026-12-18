---- MODULE Lease ----
\* Model of lease_lock.py. Each process: acquire, check it holds the lease, append.
EXTENDS Naturals, Sequences
CONSTANTS Procs, TTL, MaxTime
VARIABLES holder, expires, now, pc, ledger

Init == holder = "none" /\ expires = 0 /\ now = 0 /\ pc = [p \in Procs |-> "idle"] /\ ledger = <<>>

\* LeaseLock.acquire
ReadFree(p) == pc[p] = "idle" /\ (holder = "none" \/ expires <= now)
               /\ pc' = [pc EXCEPT ![p] = "free"] /\ UNCHANGED <<holder, expires, now, ledger>>
SetHolder(p) == pc[p] = "free" /\ holder' = p /\ expires' = now + TTL
                /\ pc' = [pc EXCEPT ![p] = "holding"] /\ UNCHANGED <<now, ledger>>

\* append_settlement: is_holder, then prepare, then append
Check(p) == pc[p] = "holding" /\ holder = p /\ expires > now
            /\ pc' = [pc EXCEPT ![p] = "checked"] /\ UNCHANGED <<holder, expires, now, ledger>>
Append(p) == pc[p] = "checked" /\ ledger' = Append(ledger, <<p, holder>>)
             /\ pc' = [pc EXCEPT ![p] = "idle"] /\ UNCHANGED <<holder, expires, now>>

Tick == now < MaxTime /\ now' = now + 1 /\ UNCHANGED <<holder, expires, pc, ledger>>

Next == Tick \/ \E p \in Procs : ReadFree(p) \/ SetHolder(p) \/ Check(p) \/ Append(p)

OneHolder == \A p, q \in Procs : pc[p] = "holding" /\ pc[q] = "holding" => p = q
OnlyHolderAppends == \A i \in 1..Len(ledger) : ledger[i][1] = ledger[i][2]
====
