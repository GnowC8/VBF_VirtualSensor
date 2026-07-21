# Counting algorithm

Zone-based + line-crossing, per `config/settings.yaml: geometry` / `tracking` /
`counting` / `orientation`. All positions are normalized 0..1 along
`geometry.motion_axis` (`x` by default), not raw pixels — see
`core/zone_manager.py`.

```
zone1 [x_min .. line_1]        zone2 [line_1 .. line_2]        zone3 [line_2 .. x_max]
  detect + classify                estimate velocity               count OK parts
  orientation (majority vote)      (Kalman), schedule nozzle        at zone3 entry
  latch NG/OK at line_1            fire time
```

1. **Zone 1 — detect & classify.** YOLO detections (`infrastructure/inference/yolo_engine.py`)
   are tracked (`core/tracker.py`, Kalman-based, `core/kalman.py`) and each track's
   orientation is decided by majority vote over `orientation.min_votes` frames
   (`core/orientation_classifier.py`), per `orientation.decision_point`.
2. **Line 1 — latch decision.** Once a track crosses `geometry.line_1`, its NG/OK
   decision is latched exactly once (`counting.latch_decision_once`) and a nozzle
   trigger request is scheduled if NG.
3. **Zone 2 — timing.** The track's Kalman-estimated velocity is used to compute an
   ETA to the nozzle at `geometry.line_2`: `t_ETA = s_remaining / v`. The reject
   pulse fires when `t_ETA` matches the total scheduled delay
   (`system_latency.*` + `actuation.fire_lead_bias_ms`).
4. **Line 2 — nozzle.** Physical (or, currently, logged-only — see below) air
   pulse of `actuation.pulse_duration_ms`.
5. **Zone 3 — count.** OK parts are counted on zone-3 entry (`counting.count_at`).

## Latency budget

`system_latency.*` in `config/settings.yaml` (camera, inference, PC→PLC,
PLC scan, valve, plus `safety_margin_ms`) is a **placeholder based on datasheet
figures**, not yet an experimental measurement. `t_total` is computed in code
from these components — it is never hardcoded as a single constant — so it can
be recalibrated once real latency is measured on the target hardware. Do not
treat any current latency number as final.

## Error attribution

The Zone 3 count depends on *both* orientation classification accuracy and
reject-timing accuracy. When evaluating results (`tools/run_pipeline_offline.py`),
these two error sources must be reported separately: a wrongly-counted part may
be a classification error (YOLO/orientation) or a timing error (nozzle fired
too early/late relative to the part's actual position), and conflating them
would misattribute the source of counting error in the thesis evaluation.

## Offline mode

`actuation.enabled=false` is the default: at this stage the reject pulse is
logged as an event only, no physical air fires. This lets the counting/timing
algorithm be validated against ground-truth video without depending on
already-measured physical latency.
