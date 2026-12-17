# Runtime Forensics

Explain what a process is doing, from a profile, trace, heap snapshot, or dump rather
than from reading code. The result is a cited diagnosis, not a fix. There are two
modes, and the evidence differs:

- **live**: capture a new signal from a running process;
- **captured**: read an artifact that already exists; do not re-run anything.

## Live capture: permission first

Attach only to a process the user named, on a machine and environment the user
allowed. Profilers, debuggers, and tracers slow the process and can pause it; a heap
snapshot can stop it for seconds and write memory contents, including secrets and
personal data, to disk. A production process needs explicit permission for that
effect. Never patch, reload, or inject code into a live process unless the user asked
for exactly that. Use approved private storage. Treat dumps as sensitive: analyze locally,
never upload them, and redact secrets and personal data from reports.

Choose the signal by symptom: a CPU profile for a spinning or slow process, a heap
snapshot or allocation profile for growing memory, a trace of events for a stall or a
visual glitch, a thread dump for a hang. Record the tool, its version, the command,
and how long it ran. Capture a baseline from a healthy period or a comparable process
when one exists.

## Captured artifact

Identify the format and open it with a tool that reads it (a DevTools or trace
viewer, pprof, a heap analyzer, a text editor for a thread dump). Record its source,
when it was taken, and what workload it covers; an artifact without that context
supports only a hedged finding. For a large artifact, load it into a form you can
query (a table of samples, frames, or nodes) before reading it.

## Reduce and attribute

- Narrow to the cause: the frames that hold the most time and the path to them; the
  retainer chain from a leaked object to a root; the thread that is blocked and what it
  waits on; the loop that fires with no input.
- Map the cause to source: file, symbol, line. A frame without symbols is not yet a
  diagnosis: resolve the symbols, or say the artifact does not carry them.
- Check the sampling: a function seen in few samples, or a capture shorter than the
  symptom, does not carry a conclusion.
- Compare matched captures if supplied, or authorized in live mode. A correlation
  is not a cause. Report a hypothesis unless evidence distinguishes the proposed
  mechanism from alternatives.

## Report

The mode, the artifact (format, source, time, workload) or the capture command, the
reduced finding, its source location, how it was confirmed or why it is a hypothesis,
and where the artifacts are. Fix nothing unless asked; with a cause known, a fix goes to
`bug-diagnosis` or `performance-verification`.
