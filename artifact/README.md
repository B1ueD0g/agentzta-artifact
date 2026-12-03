# AgentZTA review artifact

This artifact reproduces selected tables and quantitative claims in the English AgentZTA manuscript from frozen, sanitized observations. It includes a standard-library verifier and row-level data.

## Quick start

Requires Python 3.8 or later. From the artifact directory, run:

```sh
python3 verify.py
python3 paired_witnesses/verify_witnesses.py
```

The verifier checks the file manifest and prints a JSON report. A checksum, coverage, reproduction, or point-by-point comparison failure produces a nonzero exit status. The same command works in a fresh copy at any path. The verifier reads local files and writes its results to standard output.

The second command checks byte-level equality of the retained views from the two SQLite and Git witness pairs in Section 3.2. It also verifies their different recorded answers. The paired records and source provenance are in [paired_witnesses](paired_witnesses/README.md).

## Coverage

| Data | Independent work performed by the verifier |
| --- | --- |
| `data/git.jsonl` | Reclassifies the two matched readers against the frozen writer and path reference for 240 scheduled Git histories over five views. It recovers 239 scorable histories, keeps the one unscorable ref-lock history, checks reader agreement, and reports correct versus UNKNOWN field counts in every view. |
| `data/etcd.csv` and `data/etcd_native.csv` | Reclassifies 2,016 reader outputs from normalized answers and references. Verifies 1,008 matched reader comparisons with the same input equivalence class, separately checks writer, checked leaf, chain, and joint attribution, and sums native transaction outcomes. |
| `data/policy.json` | Checks decisions from both Python paths and the direct Rego comparator against the expected outcome in 72 service cases, including independent service-readback counts. Recomputes 11 approved and five additional separate-list admissions over 16 Retail policy-only queries. |
| `data/cpu.csv` | Recomputes amortized CPU per call, seven matched-block ratios at each depth/reuse setting, observed min/max, median absolute costs, and 203,000 accepted decisions. |
| `data/http.csv` | Recomputes the nearest-rank p95 of each 96-request batch, 12 paired differences in each of three conditions, and exclusive traced spans averaged over the five slowest requests within each instrumented batch. |

## Data interpretation

- **Git.** Each randomized public history alias groups its five views. Public sort order is independent of registration order, thread order, and grant-assignment order. `reference` is the normalized writer and issuance path or JSON null for the unscorable history. The two recorded registry/SQL answers are checked against this same reference. `writer` is the shared writer extractor's output. A view of a history is a repeated readout, so 1,200 views per reader represent 240 executed histories. `UNKNOWN` is a reader outcome and stays distinct from the absence of a scorable reference.
- **etcd.** The two reader rows for a history, view, and binding status share a normalized `input_class` whenever the recorded private canonical digests were equal. Input classes are scoped to one history and contain no private digests or underlying request bytes. Writer and grant tokens are also local to a history. Empty answer fields derive their meaning from the reference. An applicable field without an answer is UNKNOWN. Leaf and chain fields for the eight registered independent writers are N/A. A score or status is a captured result, and the verifier recalculates scores from the projected answers and references. The seven views reuse 72 histories. The probe was an unmodified etcd service across a private host-to-guest HTTP/JSON boundary with a shared 128 KiB, single-read, one-second budget.
- **Policy.** The case, task, cell, operation-slot, and order-slot numbers are opaque labels. The verifier reconstructs allowed pairs and the independent list product from the 2×2 grids. The Retail counts are policy queries. The projected readback counts from the other service cases independently record whether the expected row was present.
- **Performance.** CPU values are in microseconds. HTTP latency is in milliseconds, and exclusive spans are in nanoseconds. `rank_key` retains only the within-batch ordering needed to break equal elapsed-time ties. The HTTP pair key is setting and block. Instrumented timing uses the measured SQLite transaction-entry span, which includes SQLite work, waiting/retries and scheduling. The paired-file comparison changes storage and caching conditions together.

## Provenance and evidence boundary

`provenance.json` records logical identifiers and SHA-256 hashes for the frozen author-side data sources. The staged files are all a reviewer needs to run the offline computation. `SHA256SUMS` covers the exact artifact files other than the manifest itself.

The released evidence consists of outcome projections, reference categories, and recorded timings. The artifact validates aggregation and paired comparability at that boundary. New capture, behavioral re-execution, benchmark measurement, and independent deployment require separate artifacts. Raw request/response content, native command and service runtimes, model prompts and trajectories, private workload plans, signed envelopes and keys, and identifying metadata are excluded. The author-side projection used explicit field allowlists. Workflows, integrity fixtures, and revocation schedules outside the table remain outside this artifact's coverage.

## Supplementary Material

The separately supplied AgentZTA Supplementary Material reports the workflow sensitivity and environment-exclusion results referenced in the manuscript.
