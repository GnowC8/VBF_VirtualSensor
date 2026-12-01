# Experiment conventions

Future experiments invoke the same application pipeline through versioned
configuration and fresh per-run state. Do not fork a second pipeline here.

Retain recoverable source code snapshots (including dirty/untracked source),
input/model bytes or immutable references, effective configuration, dependency
versions, timestamp basis, geometry transformations, policy versions and raw
events. Hashes identify bytes but do not restore absent artifacts.

Define independent passage/trap ground truth, annotation ambiguity, matching
rules, evaluation splits and metrics before reporting accuracy. Detector metrics
are not passage/count/trap metrics. Predicted Unknown, ambiguous annotations and
unresolved trap outcomes are different categories.

Phase 1 provides no experiment executor, annotation tool or scientific results.
The synthetic smoke demo is not a measurement experiment. Sequence gaps and
processing duration provide operational diagnostics only; sequence gaps do not
measure upstream frame loss unless the source counter semantics are established.
