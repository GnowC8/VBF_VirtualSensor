# Module contracts

## Acquisition and image ownership

`FrameSource.open/read/close` has a single application owner. `read` returns
`FrameRead(FRAME, packet)`, `FrameRead(TIMEOUT)` or `FrameRead(END)`.
End-of-stream is not a device fault; exceptions signal I/O/device failure.
`close` must tolerate a partially opened source and repeated calls. Live reads
must use bounded waits. The application closes the source even when open fails.

`FramePacket.pixels` contains owned immutable packed bytes, row-major, no padding.
`FrameGeometry` declares width/height in pixels and BGR8 or MONO8. Byte length is
validated. The deliberate copy favors a safe foundation over zero-copy speed.
Future optimization requires an explicit ownership/lifetime contract.

MindVision is not implemented. Before adding it, inspect the local official SDK
documentation, establish Python/driver/DLL compatibility, enumerate/select a
device, configure a declared pixel format/trigger policy, and handle return codes.
Acquire a raw SDK buffer, run SDK image processing, copy packed pixels to owned
memory, and release that raw buffer in `finally`. Independently clean up the
output allocation and camera on initialization/processing/close failures. Do not
use OpenCV VideoCapture for MindVision acquisition. Hardware verification must
be reported separately from mocked tests. The old binding was absent at rebuild
start; it is neither imported nor restored from Git/backup into the new package.

An offline source must declare PTS semantics. Constant-FPS derived timestamps
must not be labeled exact source PTS for variable-frame-rate files. Camera/device
time resets require a new session. Recorded sources must preserve original time,
gaps and geometry instead of generating fresh observation times on replay.

## Time and geometry

`FrameStamp` carries run/session/source identity, nonnegative sequence and source
time in seconds, a `TimestampBasis`, and separate `acquired_monotonic_ns`.
The pipeline rejects changed run/session/source/basis, non-increasing sequences
and backwards source time. Equal source times are allowed for coarse clocks.
Sequence gaps count missing counter positions after the first observed frame;
they are not a scientific frame-loss metric without source semantics.

Host monotonic acquisition time is not device exposure time. JSON log wall time
is not either of them. Processing duration uses the host performance clock and
excludes source read waits; total elapsed duration includes reads and cleanup.
Do not compare monotonic times across hosts/process restarts without calibration.

Boxes use nonnegative `x_min/y_min/x_max/y_max` analysis-frame pixels with positive
area and frame bounds. Preprocessing preserves the stamp. Before changing image
dimensions or format, append a transformation description to the ordered geometry
history. Future crop/resize/rotate adapters must use documented numeric parameters
and tests sufficient to map coordinates back; opaque descriptions alone will not
establish calibrated geometric reproducibility.

Detections/tracks retain the processed frame stamp/geometry. Detector model labels
are strings, not implicitly domain classifications. Tracks contain explicit
observed/predicted evidence and OK/NG/Unknown classification; IDs are unique within
a step but are not proof of persistent physical identity.

## Observer and event contracts

Independent `TrapObserver` and `PassageObserver` receive the same immutable
`TrackingStep`. Create fresh observer state per run; one observer never mutates
the other's inputs or decides its outcomes.

`PassageEvent` means a confirmed crossing, not a candidate. It carries run-scoped
`EventKey`, source stamp, track, boundary, direction, classification and policy
version. `TrapEvent` carries trap identity and explicit passed/rejected/unresolved
outcome with equivalent provenance. Algorithms must establish supporting evidence;
type validity does not establish scientific correctness. Delayed confirmations may
refer to an earlier frame in the same timeline, never a future/other timeline.

`VirtualSensor` validates a whole batch before applying it. Exact replays are
idempotent. Reusing a key with different content fails. Only confirmed passages
increment OK/NG/Unknown totals; trap events do not count. Same track with different
passage IDs can count again. This does not solve ID fragmentation, re-entry policy,
cross-run identity or persistent exactly-once processing.

`EventCorrelator` consumes accepted events and can retain run-local association
state. Its `EventCorrelation` links existing passage/trap event keys with a policy
version. Associations are hypotheses. The pipeline checks reference types and
existence, and does not use correlation to revise an already counted passage.

## Logging, failures and reproducibility

The pipeline validates/deduplicates event batches, correlates their facts, then
updates the sensor projection and logs accepted results. Invalid correlation
references fail before a count update. The event sink logs supplied facts as structured JSON with separate wall-clock
log time. Summary stdout and diagnostic stderr are separate. An I/O or component
error fails the run; there is no successful partial-count summary. Logging and
in-memory projection are not transactional. Retry a failed run with fresh state;
persistent replay/checkpoints need a later contract. Memory use for event history
and deduplication is unbounded by design in the finite foundation demo; do not
claim readiness for indefinite live operation.

Version-1 YAML has exact required keys, duplicate-key rejection, safe tags,
finite numeric validation, explicit synthetic kind and resource bounds.
`validate-config` opens no source. Run/session UUIDs are fresh. Effective config
is emitted at run start. These are diagnostics, not a full immutable experiment
manifest; no exact dependency lock, source snapshot or artifact recorder is built.
Future reproducibility requires recoverable inputs/code/model/config/environment,
independent truth and evaluation protocols, as outlined in `experiments/README.md`.
