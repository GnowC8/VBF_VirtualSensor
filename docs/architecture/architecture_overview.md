# Current Research Workbench integration (2026-12-03)

See [workbench evidence and architecture](../workbench.md). The current
AcquisitionService owns one camera/video source and injects a borrowed source lease
into the existing Pipeline; the HTTP adapter and shared canvas observe owned frame
packets. Start/stop acquisition and connect/disconnect device are separate operations.
The following original foundation description is historical; implemented module
status is superseded by workbench.md. No algorithm scope is added in Phase01–02.

# Architecture overview

## Purpose and scope

Build a maintainable research foundation for output-part counting and mechanical
trap observation in a vibratory bowl feeder. Phase 1 is one Python package,
`bowlfeeder`, with explicit interfaces and no dependencies on discarded source.
This clean rebuild supersedes the previous parallel `bowlvision` strategy.

Use a **modular monolith**: one local process, several focused capabilities.
Ports are `Protocol` interfaces in `core.interfaces`; concrete components are
selected only by `bowlfeeder.main`. There is no service broker, plugin registry,
global mutable service singleton or compatibility layer.

## Execution path

```text
FrameSource -> owned FramePacket + FrameStamp
                     |
                 Preprocessor -> Detector -> Tracker
                                               |
                          same immutable TrackingStep
                               /               \
                        TrapObserver       PassageObserver
                               \               /
                                typed events
                                     |
                        validate identity and deduplicate
                                     |
                              EventCorrelator
                                     |
                         VirtualSensor count projection
                                     |
                          EventSink + count snapshot
```

The pipeline validates run identity and suppresses exact event replays before
correlation. The sensor projection then accepts confirmed passages and trap facts,
independently safeguards event identity, and counts passage events only.
Correlation remains independent of counting and does not establish physical
identity or alter classifications. Both observers receive
the same tracking object and are separately instantiated. In Phase 1 they return
no events. Test-only observers inject established facts to verify the contracts.

The pipeline is synchronous and single-use, has one source owner and always
closes that source, including partial-open/read/stage failures. It distinguishes
timeout from EOF and bounds consecutive timeouts. Future live scheduling, a stop
request and backpressure belong to application orchestration, not observer logic.
Camera, video and recorded-frame sources will use this same pipeline contract.

## Implemented modules

| Area | Responsibility |
|---|---|
| `core/models.py` | Immutable frames, source timing, analysis geometry, detections, track evidence and count snapshots. |
| `core/events.py` | Run-scoped confirmed passages, trap outcomes and explicit event associations. |
| `core/interfaces.py` | Source, preprocessor, detector, tracker, independent observers, correlator, projection and sink protocols. |
| `acquisition/synthetic.py` | Finite deterministic packed frames with declared synthetic source time and separate host acquisition time. |
| `vision/smoke.py` | Identity preprocessing, explicitly empty detector and tracker; no vision inference. |
| `sensing/smoke.py` | Disabled observers and correlator; no scientific outcome inference. |
| `sensing/virtual_sensor.py` | Run-local idempotent projection of supplied confirmed events, including Unknown. |
| `application/pipeline.py` | Interface-driven timeline/geometry checks, fan-out, deduplication, correlation and logging. |
| `application/runtime.py` | Explicit safe YAML load and strict versioned schema validation. |
| `application/recorder.py` | JSON log formatter and event sink; no automatic artifact files. |
| `main.py`, `__main__.py` | CLI, fresh run/session creation and composition. |

Empty target examples such as `mindvision.py`, `video_source.py`, `frame_buffer.py`,
`tracking.py`, `geometry.py`, observer algorithms and an experiment framework are
not created until they contain implemented, tested responsibilities.

## Research safeguards

- A detection is a frame observation, not a unique object or passage.
- Track IDs are session-scoped association hypotheses. Predicted state is distinct
  from a new observation, and ID fragmentation is not solved by event deduplication.
- Only confirmed passage events contribute to the current run-wide projection.
  It sums every supplied confirmed passage, including repeated physical crossings;
  a future versioned policy must define the counting boundary/direction/scope.
- Trap disappearance does not prove rejection. Unresolved outcomes remain explicit.
- Predicted Unknown, ambiguous ground truth and unresolved trap outcome differ.
- Source time, host acquisition time, wall-clock log time and processing duration
  are separate; synthetic source FPS is not measured processing speed.
- Source-frame sequence gaps are diagnostics, not established device frame loss.
- No test here establishes detector, passage or trap accuracy or hardware support.
