# Ops notes (last quarter)

- Players report rubber-banding and enemies that freeze for half a second in full rooms.
- Input-to-visible-state p95 is about 900 ms at 40 concurrent rooms; target is under 100 ms.
- The inputs table grows by roughly 30 million rows a day; the nightly vacuum takes 2 hours.
- Two apply-input jobs for the same room sometimes overwrite each other's state.
