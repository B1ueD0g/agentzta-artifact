# AgentZTA Review Artifact

This repository accompanies *AgentZTA: Effect Attribution for Tool-Calling Agents*. It provides sanitized, frozen experimental records and two Python verifiers for checking selected results about writing attempts, checked grants, authorization decisions, and the reported performance comparisons.

## Verify the results

Use Python 3.8 or later. The verifiers use the standard library and run offline.

```sh
git clone --branch v1.0.0 https://github.com/B1ueD0g/agentzta-artifact.git
cd agentzta-artifact
python3 artifact/verify.py
python3 artifact/paired_witnesses/verify_witnesses.py
```

The first verifier emits a JSON report. Its manifest covers the 13 payload files in `artifact/`. The witness verifier checks the matched SQLite and Git audit views and their recorded answers. Extracted release ZIPs have the same paths and commands.

| Evidence | Recalculated result |
| --- | --- |
| Git attribution | 240 scheduled histories, including 239 scorable histories across five views. |
| Native etcd attribution | 72 histories and 1,008 matched reader inputs after projection. |
| Policy checks | 72 service cases and 16 Retail policy queries. |
| Performance | Amortized checking CPU and paired HTTP tail-latency summaries. |
| Controlled witness pairs | SQLite histories with distinct writers and Git histories with distinct checked grants. |

The [artifact guide](artifact/README.md) describes the data and scoring rules for each comparison. [Provenance](artifact/provenance.json) records logical source identifiers and SHA-256 hashes of frozen author-side inputs. The artifact manifest binds the public files used for the recalculation.

The released records are projections of fixed experiments. The verifiers recompute the reported quantities from those records. Repeating native capture, model runs, and timing measurements requires the original experiment environments.

## Cite this release

Use [CITATION.cff](CITATION.cff) and identify release **v1.0.0** when citing the checked dataset and verifier. The release is available for public access and review. For permission to reuse or redistribute it, contact the rights holders.
