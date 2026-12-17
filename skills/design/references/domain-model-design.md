# Domain Model Design

Design the facts and changes the system must represent, not the endpoints or
methods that expose them. Start with one real operation and the consumer that
needs its result. A design is enough; do not build the feature.

## Find the facts

Trace the operation from input to observable effect. For each fact that changes,
name who can decide it, who reads it, how they look it up, and how long it must
survive. Distinguish a source of truth from a derived view. If the view must be
stored, say how it catches up and what a reader may see while it lags.

Choose the smallest representation that supports those reads and writes. A list
may suffice; an index earns its maintenance cost when a real lookup needs it.
Keep a local rule local. When several paths reconstruct the same decision, put
it in the model they share.

## Make illegal combinations hard to express

State the invariant in domain terms. Show the smallest type or schema that
rules out a concrete violation. Use distinct types for confusable identities,
derive types from an authoritative schema where available, and handle variants
exhaustively. Decode raw values at entry. Name the constraint or atomic check
for rules that depend on other records or can change after decoding.

For a lifecycle, show which event takes which state to which result, including
who may trigger it, what effect it commits, and how an invalid transition is
observed. For example, model an export as queued, running, ready with a file,
or failed with a reason. A tagged state rules out ready without a file; it
cannot stop a late worker overwriting a newer attempt. Check the attempt and
state together at the write.

## Check competing and interrupted writes

- For concurrent writers, ask what must change together. Give independent facts
  separate write targets and combine them on read if the reader tolerates that
  view. For a shared invariant, identify the operation that enforces it and
  walk through two competing writes, including what the loser observes.
- For work that can resume or repeat, distinguish another attempt from new
  intent. Trace a repeat after success and a stop at each durable change or
  external effect. From the evidence left at each stop, show how a retry can
  finish missing work without duplicating it. If an effect cannot be confirmed
  or safely repeated, keep the outcome unknown and specify how to reconcile it.

## Hand back the model

Give the proposed shape, its owners and invariants, and walk one normal case
and the most revealing counterexample through it. Say which invalid state or
repeated decision disappears, what still needs runtime enforcement, and which
unresolved product decision would change the model. Omit concerns the operation
does not have.
