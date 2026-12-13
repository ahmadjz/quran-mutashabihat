# Maintaining the dataset

## Provenance decisions

The seven original seed groups are the maintainer's examples and are sourced from the maintainer as a memorizer. They cover Yusuf 12:11/12:12; Nahl 16:84/16:89 and 16:89/16:102; 16:127/27:70; the ten-place ما كسبت / ما عملت family; and the two separate Anfal groups (8:15,20,24,27,29,45 and 8:64,65,70). The provenance and inclusion choices are documented in [the maintainer's recorded decisions](https://github.com/ahmadjz/grey-mushaf/blob/9f36e066d0d1350d795ac8e8f3c125171113e626/docs/rulings.md).

`verified` means the cited inclusion and coordinates were reviewed, not that an independent scholar has endorsed this dataset. Source references are attached to every member. The original seed source explicitly names differing terms only for the ما كسبت / ما عملت family. Later imports may merge seeds into larger entries, extend their ranges and add differing-word highlights with their own `diff_source_ids` and `diff_evidence`. Every seed phrase must remain covered. Adding a highlight requires its own source evidence; coordinate validation alone is insufficient.

## Format and authoring

`schema.json` describes each entry. Files `data/NNN.json` contain arrays; store each entry once under the numerically lowest surah among its members. IDs remain stable when more members are added. Kinds are `pair`, `family`, `continuation`; statuses are `candidate` or `verified`. Candidates are validated but excluded from releases. See [docs/format.md](docs/format.md) for the portable format and every CSV field.

An ayah is `surah:ayah`; ranges and optional `diff` use **1-based inclusive app cells** in the `qul-v4-hafs` location system. A multi-token cell such as `يا ايها` or `يا ابانا` counts once. Number-only ayah-circle rows are excluded without renumbering remaining cells. Ranges must be sorted and disjoint; diffs must be contained in ranges and have explicit evidence. Authoring files contain coordinates and citations. Portable exports add verbatim Tanzil text and token selections. Membership ranges supply lookup cells; absent `diff` means no differing-word highlight is claimed.

## Consolidate imports and existing entries

Run `python3 tools/dataset.py merge` before strict validation/build. It structurally validates
staging data first, then consolidates equal ayah sets and strict subsets. Pair/family entries
are compatible; continuation only merges with continuation. Mixed-status relationships are
skipped and reported: candidates never promote or modify verified entries. The strict validator
rejects remaining mergeable equal/subset relationships; skipped kind/status mismatches are allowed.

Equal sets retain the lexically smallest ID (not import order or an inferred age). Strict subsets
retire into every compatible maximal superset. Original contributions are collected smallest-first
at the fixpoint, once per final target, avoiding evidence duplication through diamond chains.
Survivors keep their IDs and owning files. All marked cells, diffs, full citations, evidence and
distinct notes survive. See [the field guide](docs/format.md) for aliases and evidence labels.

Every run, including a no-op, writes a report to `reports/merge-<input-sha256>.json` by default;
`--report reports/<unique-run-name>.json` selects a run-specific path outside `data/`. Commit each
report and retain earlier reports: they are the public retired-ID to final-target mapping. Reports
include direct child/target operations, final targets, source aliases, status/kind skips, and
partial overlaps sharing at least two ayahs before and after consolidation. Partial overlaps
are not merged. The release-8 migration is [recorded here](reports/merge-release-8.json).

Prepare the frozen v7 cache fixture from this repository's root, using Python with
`jsonschema` installed. Keep the proof directory under grey-mushaf's ignored
`docs/runs/shots/`, so the source snapshot and cache payload survive between runs:

```sh
V7_PROOF=/absolute/grey-mushaf/docs/runs/shots/merge-v7-proof
mkdir -p "$V7_PROOF/source"
git archive 8d9ed2c tools data third_party schema.json export/schema.json > "$V7_PROOF/source.tar"
tar -xf "$V7_PROOF/source.tar" -C "$V7_PROOF/source"
python3 "$V7_PROOF/source/tools/dataset.py" build --version 7 --output "$V7_PROOF/dist" --export-output "$V7_PROOF/export"
```

Use the historical tooling as well as data: current strict validation rejects the
unconsolidated v7 relationships. Set `MUTASHABIHAT_DIST` to the frozen v8 build's
`dist/`, and `MUTASHABIHAT_V7_DIST` to the v7 build above. These two releases are
historical fixtures, independent of the current release. Then run the app compatibility
proof from the grey-mushaf `app/` directory, with Flutter on PATH and `V7_PROOF` still set:

```sh
MUTASHABIHAT_DIST=/absolute/frozen-v8/dist MUTASHABIHAT_V7_DIST="$V7_PROOF/dist" heavy flutter test --concurrency=2 ../../quran-mutashabihat/tests/app_payload_test.dart
```

This seeds the app cache with the frozen v7 manifest and payload, upgrades to
the frozen v8 manifest and payload, and checks that retired ids
disappear from entries and indexes. It also checks all cells, rejects a forged index,
and proves cached v8 restart.

## Validate and build

Python 3.11+ on Linux. Install `requirements-dev.txt` in a virtual environment, or use the
commands below with [uv](https://docs.astral.sh/uv/). A public checkout includes all inputs needed
for validation and both builds. It needs no QUL DB, account, or downloaded text at build time.
Run commands from the repository root, with `N` set to the next positive integer release version:

```sh
uv run --no-project --with jsonschema python3 tools/dataset.py validate
uv run --no-project --with pytest --with jsonschema python3 -m pytest -q tests/
uv run --no-project --with jsonschema python3 tools/dataset.py build --version "$N"
```

The build checks both [pinned Tanzil files](third_party/tanzil/README.md) by SHA-256, then validates
all authoring entries, including candidates. It filters verified entries once and uses that list
for both app and portable outputs. It does not modify the authoring records.

Outputs:

- `dist/mutashabihat.json` and `dist/version.json`: unchanged app serialization, ignored by git.
- `export/mutashabihat.json`, `export/mutashabihat.csv`, `export/LICENSE-TANZIL.txt`, and
  `export/csv/NNN.csv`: deterministic portable outputs, committed to git.
- `export/schema.json`: the versioned portable format definition; copied into custom export
  destinations by the build. Edit it deliberately when the portable format changes.

Use `--output /path/to/dist --export-output /path/to/export` for isolated builds. The directories
must differ. A rebuild removes obsolete generated `csv/NNN.csv` tables. Per-surah CSVs must each
be below 512,000 bytes; an oversized table fails with its name/size and no rows are truncated.
GitHub documents its [512 KB rendering limit](https://docs.github.com/en/repositories/working-with-files/using-files/working-with-non-code-files#handling-errors).

Schema compatibility and release version are separate. Bump the positive integer release version
for changed data or portable release bytes; never reuse a version for different bytes. Update
the README version, counts and per-book source table, plus `CITATION.cff`, rebuild,
and commit all generated export files. Adding a
book requires editing `data/` once: add precise citations and member source IDs, add differing-word
evidence only where supported, then validate/build both outputs together.

Tests cover every entry/member, all 6,236 ayahs, the 112 prefixed basmalas, standalone signs,
the 37:130 two-token cell, CSV round-trips, per-surah completeness/size, candidates, deterministic
bytes, exact legacy app hashes, and an isolated public build. Seed phrase expectations use
hand-reviewed Uthmani text, so the default suite needs no private DB. Write new tests red first.

## Optional maintainer QUL check

```sh
uv run --no-project --with jsonschema python3 tools/dataset.py validate --words /path/to/imlaei-simple.db
```

An explicit `--words` compares the complete QUL lexical-cell coordinate set against Tanzil for
all 6,236 ayahs. A missing DB, differing ayah coverage, or changed cell IDs fails. It compares cell
IDs/counts, not the differently spelled Imlaei and Uthmani text. No private content is exported.
Use the extracted DB or separate `imlaei[-simple].db.zip`; `qul.zip` contains matching data,
not a word-table archive. ZIP reading selects one bounded database in a temporary directory.

## Spreadsheet import proof

The default suite runs `tests/test_spreadsheet.py` when LibreOffice is installed. It imports the
complete generated CSV into a real ODS spreadsheet, checks every cell against the CSV, checks
that surah/ayah are numeric, and checks that all other populated columns remain text with no
formulas. If LibreOffice is absent, pytest explicitly reports the skipped application proof;
the ordinary CSV round-trip tests still run. To run the application proof explicitly:

```sh
uv run --no-project --with pytest --with jsonschema python3 -m pytest -q -rs tests/test_spreadsheet.py
```

For a manual headless conversion after building (use a fresh temporary profile/output directory):

```sh
libreoffice -env:UserInstallation=file:///tmp/mutashabihat-calc-profile \
  --headless \
  --infilter='Text - txt - csv (StarCalc):44,34,76,1,1/2/2/2/3/1/4/1/5/2/6/2/7/2/8/2/9/2/10/2/11/2/12/2/13/2/14/2,1033,false,false,true,false,false,0,false,false,false' \
  --convert-to ods --outdir /tmp/mutashabihat-calc-proof export/mutashabihat.csv
```

These [filter options](https://help.libreoffice.org/latest/en-US/text/shared/guide/csv_params.html)
specify comma, double quote, UTF-8, numeric columns 3/4, and text elsewhere. Special-number and
scientific-notation detection, whitespace trimming, and formula evaluation are disabled.
README instructions cover interactive Excel, Google Sheets, and LibreOffice imports.

Run the compatibility proof with frozen v9 and the staged explained v10 dist
directories. The proof checks a download, cache reopen, and schema-1 index equality
against the unchanged app reader. It fails if either input is missing.

```sh
cd /path/to/Quran/app
MUTASHABIHAT_V9_DIST=/absolute/v9/dist MUTASHABIHAT_V10_DIST=/absolute/v10/dist \
  flutter test ../../quran-mutashabihat/tests/app_explanations_payload_test.dart
```

## GitHub release after the closing gate

The reviewed release commit and its `vN` tag must first be available remotely through the
authorized release process. The writer does not push or publish. After the closing gate, an
authorized releaser writes the release notes to a file and attaches exactly these four assets:

```sh
gh release create "v$N" \
  --repo ahmadjz/quran-mutashabihat \
  --verify-tag \
  --title "Release $N" \
  --notes-file /path/to/release-notes.md \
  export/mutashabihat.json \
  export/mutashabihat.csv \
  export/schema.json \
  export/LICENSE-TANZIL.txt
```

`--verify-tag` refuses automatic tag creation against an unintended commit. If the release already
exists, use `gh release upload "v$N" --repo ahmadjz/quran-mutashabihat` with the same four paths.
Do not overwrite existing assets with different bytes. Per-surah tables stay in the tagged repo.
See the CLI [create](https://cli.github.com/manual/gh_release_create) and
[upload](https://cli.github.com/manual/gh_release_upload) documentation. Download the attached
assets to a temporary directory and compare their hashes with the committed files after upload.

## Publish the app dataset after the closing gate

First provision `/srv/mushaf.ahmadjz.tech/web/mutashabihat` and deploy the explicit PocketBase JSON hooks from grey-mushaf. This uses the existing web bind mount; only `pocketbase-mushaf` is restarted. Dataset updates need no hook restart.

VPS writes require the closing gate and explicit publication authorization.
Build from the reviewed checkout. The pre-publish check independently builds
committed HEAD in a temporary directory, using the release version in
`CITATION.cff`, and compares both files against `dist/`. The after-gate command
requires the same comparison before opening the remote transport.

```sh
python3 tools/dataset.py build --version "$N"
python3 tools/publish.py dist --check-head
python3 tools/publish.py dist --local /absolute/existing/test-directory
python3 tools/publish.py dist --after-gate
python3 tools/check_live.py --base https://mushaf.ahmadjz.tech/datasets/mutashabihat/ --artifacts dist --old-version "$((N-1))" --smoke-vps
```

Public base: `https://mushaf.ahmadjz.tech/datasets/mutashabihat/`. `version.json` is served with `no-store`; its `url` identifies `releases/<version>/mutashabihat.json`, served immutably. Public GET/HEAD use JSON MIME. No staging files or neighbouring web/private assets are routed publicly.

Publishing stages only the two artifacts and the standalone commit helper. The destination host verifies byte count, SHA-256 and embedded version, under an exclusive file lock. Existing releases cannot change; version regression is refused. The release is installed first and the pointer replaced atomically last. An identical retry is allowed. Old releases are retained. Interrupted staging is never served; retry uses a fresh stage, and failed stages remain for diagnosis. A crash after release installation but before pointer replacement is recoverable by retrying identical artifacts. Tests execute the SSH transport commands locally through a substitute transport and deliberately corrupt a transfer; they do not contact the VPS. Gate proofs in grey-mushaf also use real local PocketBase HTTP. For subsequent releases, pass `--old-version <previous-version>` to the HTTP checker to prove retention. Version 1 has no earlier production release; local tests prove version 1 remains served after publishing version 2.

CC0 applies to this project's authored material; see `LICENSE`. Tanzil text is CC BY 3.0 with
verbatim-only terms, credited in every CSV row and fully noticed in JSON, the first data row of
every CSV, and `export/LICENSE-TANZIL.txt`. First-row notices are appended unchanged to the short
credit in the `text_source` cell, using standard quoted multiline CSV. Keep the sidecar with
redistributed CSVs too. Do not edit the pinned
text, normalize its Unicode, remove signs from full ayahs, or insert brackets into ayah text.
CC0 does not relicense reference databases, books, or other third-party assets.
