---------------------------- MODULE Mailbox ----------------------------
EXTENDS Naturals, Sequences, FiniteSets

CONSTANTS Msgs, MaxAttempts

VARIABLES sent, inflight, delivered, acked, attempts

vars == <<sent, inflight, delivered, acked, attempts>>

Init == /\ sent = {}
        /\ inflight = {}
        /\ delivered = <<>>
        /\ acked = {}
        /\ attempts = [m \in Msgs |-> 0]

Send(m) == /\ m \notin sent
           /\ sent' = sent \cup {m}
           /\ inflight' = inflight \cup {m}
           /\ attempts' = [attempts EXCEPT ![m] = 1]
           /\ UNCHANGED <<delivered, acked>>

Deliver(m) == /\ m \in inflight
              /\ delivered' = Append(delivered, m)
              /\ inflight' = inflight \ {m}
              /\ UNCHANGED <<sent, acked, attempts>>

Ack(m) == /\ m \in sent
          /\ \E i \in 1..Len(delivered) : delivered[i] = m
          /\ acked' = acked \cup {m}
          /\ UNCHANGED <<sent, inflight, delivered, attempts>>

Lose(m) == /\ m \in inflight
           /\ inflight' = inflight \ {m}
           /\ UNCHANGED <<sent, delivered, acked, attempts>>

Retry(m) == /\ m \in sent \ acked
            /\ m \notin inflight
            /\ attempts[m] < MaxAttempts
            /\ inflight' = inflight \cup {m}
            /\ attempts' = [attempts EXCEPT ![m] = @ + 1]
            /\ UNCHANGED <<sent, delivered, acked>>

Next == \E m \in Msgs : Send(m) \/ Deliver(m) \/ Ack(m) \/ Lose(m) \/ Retry(m)

Spec == Init /\ [][Next]_vars /\ WF_vars(\E m \in Msgs : Deliver(m))

NoDuplicateDelivery == \A i, j \in 1..Len(delivered) : delivered[i] = delivered[j] => i = j

EventuallyAcked == \A m \in Msgs : (m \in sent) ~> (m \in acked)
=============================================================================
