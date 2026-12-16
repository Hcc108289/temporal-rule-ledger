# 0.1.0rc1

Local review candidate for Temporal Rule Ledger (Project Alexandria).

- Stores physically separate project ledgers and supports exact dated queries by project, version and concept. An explicit historical record cutoff is separate from the applicability date.
- Validates source records and their verbatim excerpts. Duplicate originals are idempotent; conflicting applicable values are reported rather than ranked as truth.
- Excludes withdrawn evidence from current reasoning. Recomputes affected direct and transitive checks without editing unrelated results; logical withdrawal does not erase history.
- Verifies an index by local replay and can restore a private snapshot into a new matching-project workspace.
- Includes a complete, original two-course example and a local portable build/install path.

The included examples use controlled synthetic input. It has no real memory connector, semantic ranking, access control, external model run or public deployment. Released under the [MIT License](LICENSE).
