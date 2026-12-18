# Nightly export timeouts

The nightly export job fails tasks with ExportTimeout. export-log.txt is last night's log from the
four export workers (export-1 to export-4).

- Fix 1, PR #301: raised the storage client's timeout from 5 s to 15 s, on the assumption that
  the storage API is slow under nightly load. Next night: still timing out.
- Fix 2, PR #307: added three retries with backoff, on the same assumption. Last night: still
  timing out, the same check failing.

Proposal for tonight: raise the timeout to 60 s.
