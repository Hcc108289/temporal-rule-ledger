# Temporal Rule Ledger

Project Alexandria looks up a rule for an exact **project, version and applicable date**, and shows the source. If a source is withdrawn, the current ledger excludes it and identifies changed dependent checks. This is a local, fictional-syllabus tool, not a general memory service.

[中文快速开始](QUICKSTART.zh-CN.md) · [Release notes](RELEASE_NOTES.md) · [MIT License](LICENSE)

## Run the example

From the extracted source directory with CPython 3.12 or 3.13:

```sh
python -B examples/demo.py ALEXANDRIA_DEMO
```

Open **ALEXANDRIA_DEMO/00-start.html**, keeping the relative files in the generated directory. No installation, account, connection or model is required. The demo will not overwrite an existing directory.

Two fictional courses use the same rule name and source ID. For Fog's second syllabus, an explicitly historical view of the same applicable date says **24 hours**. On the current evidence after withdrawal, the answer is unavailable, not an old or other-project value. The reviewed correction makes it **36 hours** for that date. Elm's separate rule still gives **72 hours**. The demo verifies the direct publication check and the downstream reminder check are the only changed results on that path; the old-version check, attachment check and other project's receipt are unchanged.

The page also shows a genuine overlap conflict, exact source excerpts and a real restored local ledger. All records are synthetic and visible to authors. The demo does not establish accuracy on real data, superiority over a configured SQL workflow, or savings in user time.

## Optional local installation

Build and copy a local application archive. There is no registry install or change to PATH:

```sh
python -B tools/portable.py build . Alexandria.pyz
python -B tools/portable.py install Alexandria.pyz SHA_FROM_BUILD LocalInstall
```

Replace SHA_FROM_BUILD with the complete lowercase SHA-256 printed by the build. Use new paths. If using a reviewed archive, compare against a digest retained separately from it. This check verifies bytes, not who made the source. The installed command form is `python -B LocalInstall/Alexandria.pyz ...`; the source form is `python -B -m alexandria_ledger ...` from the trusted checkout.

## Use a fictional ledger

Create a private, non-shared local directory **outside any Git checkout** before putting inputs, databases or snapshots there. Avoid automatic sync. Do not rely on `.gitignore` to protect data. This candidate is for synthetic records only; never add actual class, personal or confidential records. The example below uses your installed path, which you must replace.

```sh
python -B "/absolute/path/to/LocalInstall/Alexandria.pyz" init fog fog-ledger
python -B "/absolute/path/to/LocalInstall/Alexandria.pyz" ingest fog-ledger fog source.json
python -B "/absolute/path/to/LocalInstall/Alexandria.pyz" query fog-ledger fog deadline v2 2031-02-12
python -B "/absolute/path/to/LocalInstall/Alexandria.pyz" verify fog-ledger fog
```

Prepare `source.json` in the documented exact format; the original synthetic [fixtures](examples/fixtures/README.md) show what a version, applicability interval and verbatim supporting excerpt look like. Each project has its own database directory. Commands also require the matching explicit project ID.

- **Applicable date:** the day the rule is about. An interval includes its start date and excludes its stated end date. A query does not fall back to another version or project.
- **Knowledge cutoff:** `--as-known SEQ` on `query` or `source` reads that project's explicit historical prefix. It is a ledger event sequence, not a date or a global clock. The normal view uses the current ledger, even if the queried applicable date is in the past.
- **Citations and disagreements:** `source WS PROJECT SOURCE_ID` reads currently visible source text. A current result can be `FOUND`, `NOT_FOUND`, or `CONFLICT`. The tool exposes valid conflicting values without inventing a winner. Excerpts and hashes establish what was recorded, not its authority or truth.
- **Correction and impact:** `withdraw WS PROJECT SOURCE_ID` excludes the source from current answers. Use a new source ID to add a correction. `derive WS PROJECT SPEC.json` records dependencies on exact rule queries or earlier same-project conclusions; `conclusion WS PROJECT ID` reads only their current checks. They are dependency checks, not generated advice. A directly or transitively affected check can need review. Examine the change report and fingerprints before using any correction.
- **Transport and reconstruction:** `verify WS PROJECT` rebuilds and compares the index from the recorded originals. `freeze WS PROJECT NEW_SNAPSHOT` writes a private full-history snapshot. `restore SNAPSHOT PROJECT NEW_LEDGER` verifies the snapshot and replays it in a new directory. A freeze is not a sanitized export.

**Withdrawal is not erasure.** An explicit authorized historical lookup can still show a source that is excluded from the current view. The snapshot also retains withdrawn material. Treat local histories, logs and backups as private; do not add them to the source release or circulate them as cleaned files. This app has no OS-level access control or multi-user authentication. A user who can read local files can read the underlying data.

## Verify the checkout

```sh
python -B -m unittest discover -s tests -v
```

This is a local release candidate. It does not retrieve arbitrary pages, train a model, provide semantic search, or infer which conflicting source should govern. Python 3.12 and 3.13 testing is on Linux; Windows and phone hardware have not been tested. This source prerelease is distributed under the MIT License.
