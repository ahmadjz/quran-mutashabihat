# Quran mutashabihat

An independently curated, CC0 dataset of passages a memorizer can confuse. This is
`ahmadjz/quran-mutashabihat`. Inclusion is based on a memorizer, a cited book or a
curated list, rather than automatically generated word matches. It is not exhaustive.

## First release and provenance

The seven seed entries are the owner's examples, explicitly accepted as sourced
from the owner, a memorizer, in R181–R183 of
[grey-mushaf's recorded decisions](https://github.com/ahmadjz/grey-mushaf/blob/9f36e066d0d1350d795ac8e8f3c125171113e626/docs/rulings.md).
They cover Yusuf 12:11/12:12; Nahl 16:84/16:89 and 16:89/16:102;
16:127/27:70; the ten-place ما كسبت / ما عملت family; and the two separate Anfal
groups (8:15,20,24,27,29,45 and 8:64,65,70).

`verified` means the cited inclusion and coordinates were reviewed, not that an
independent scholar has endorsed this dataset. Source references are attached to
every member. Among the seeds, only R183 explicitly names the differing terms, so
only that family's differing terms carry `diff`, with `diff_source_ids` and
`diff_evidence`. The other seeds intentionally assert no differing-word highlights.
Adding a highlight requires its own source evidence; coordinate validation alone
is insufficient.

References we learn from and check against (not imported datasets):

- [Waqar144/Quran_Mutashabihat_Data](https://github.com/Waqar144/Quran_Mutashabihat_Data),
  a CC0 list of ayah-level relationships.
- [Quranic Universal Library (QUL)](https://qul.tarteel.ai/), including its word
  locations and lists. Its original databases, archives, fonts and extracted lists
  stay outside this repository. Its licence is not represented as CC0 here.
- **درة التنزيل وغرة التأويل**: 288 verified entries, covering the whole book, use the first
  edition, جامعة أم القرى ١٤١٨ هـ, under owner rulings R186–R187.
  Book entries cite the volume, printed page and Shamela page ID.
  Highlights appear only where the author names the differing words.
- **البرهان في توجيه متشابه القرآن** (al-Karmani, also titled أسرار التكرار في القرآن): 271 verified
  entries covering the whole book, plus 188 existing entries that cite it as a second source
  where it compares exactly the same places. Edition تحقيق عبد القادر أحمد عطا، دار الفضيلة;
  entries cite the printed page, item number and Shamela page ID.
  Highlights appear only where the author names the differing words.
- **ملاك التأويل** remains a bibliographic reference for future research. No book
  text or reference word table is included in this repository.

## Format and authoring

`schema.json` describes each entry. Files `data/NNN.json` contain arrays; store each
entry once under the numerically lowest surah among its members. IDs remain stable
when more members are added. Kinds are `pair`, `family`, `continuation`; statuses are
`candidate` or `verified`. Candidates are validated but excluded from releases.

An ayah is `surah:ayah`; ranges and optional `diff` use **1-based inclusive app
cells** in the `qul-v4-hafs` location system. A multi-token cell such as `يا ايها`
or `يا ابانا` counts once. Number-only ayah-circle rows are excluded without
renumbering remaining cells. Ranges must be sorted and disjoint; diffs must be
contained in ranges and have explicit evidence. The dataset contains coordinates
and citations, not full ayahs or a word table. Consumers can render whole ayahs
using their own word assets. Membership ranges supply lookup cells; absent `diff`
means no differing-word highlight is claimed.

## Validate and build

Python 3.11+ on Linux. Install `requirements-dev.txt` in a virtual environment,
or use the commands below with `uv run --no-project --with pytest --with jsonschema`.
The validator **requires an explicit private word-table path** and fails if absent.
Use the owner's extracted Imlaei SQLite DB or the separate `imlaei[-simple].db.zip`.
`qul.zip` contains matching data and is not a word-table archive. ZIP reading selects
one database and writes only into a temporary directory, removed after validation.

```sh
python3 tools/dataset.py validate --words ../Quran/assets-src/qul-v4/words/imlaei-simple.db
python3 -m pytest -q tests/
python3 tools/dataset.py build --words ../Quran/assets-src/qul-v4/words/imlaei-simple.db --version 1
```

The real-data seed test uses the sibling owner's DB; missing data is a visible
failure, never a silently skipped proof. Short hand-reviewed test phrases check
every member's range and both multi-token examples. No source database is committed.

Builds produce deterministic `dist/mutashabihat.json` (schema/version, verified
entries, `by_word` and `by_surah` indexes) and `dist/version.json` (schema/version,
relative immutable URL, SHA-256, byte count). Schema compatibility and release
version are separate. Bump the positive integer release version for changed data;
never reuse a version for different bytes. App integration is a separate project.

## Publish after the closing gate

First provision `/srv/mushaf.ahmadjz.tech/web/mutashabihat` and deploy the explicit
PocketBase JSON hooks from grey-mushaf. This uses the existing web bind mount;
only `pocketbase-mushaf` is restarted. Dataset updates need no hook restart.

```sh
python3 tools/publish.py dist --local /absolute/existing/test-directory
# VPS writes are gated and must be explicitly authorized:
python3 tools/publish.py dist --after-gate
python3 tools/check_live.py --base https://mushaf.ahmadjz.tech/datasets/mutashabihat/ --artifacts dist --smoke-vps
```

Public base: `https://mushaf.ahmadjz.tech/datasets/mutashabihat/`.
`version.json` is served with `no-store`; its `url` identifies
`releases/<version>/mutashabihat.json`, served immutably. Public GET/HEAD use JSON
MIME. No staging files or neighbouring web/private assets are routed publicly.

Publishing stages only the two artifacts and the standalone commit helper. The
destination host verifies byte count, SHA-256 and embedded version, under an
exclusive file lock. Existing releases cannot change; version regression is
refused. The release is installed first and the pointer replaced atomically last.
An identical retry is allowed. Old releases are retained. Interrupted staging is
never served; retry uses a fresh stage, and failed stages remain for diagnosis.
A crash after release installation but before pointer replacement is recoverable
by retrying identical artifacts. Tests execute the SSH transport commands locally
through a substitute transport and deliberately corrupt a transfer; they do not
contact the VPS. Gate proofs in grey-mushaf also use real local PocketBase HTTP.
For subsequent releases, pass `--old-version <previous-version>` to the HTTP checker
to prove retention. Version 1 has no earlier production release; local tests prove
version 1 remains served after publishing version 2.

CC0 applies to this project's authored material; see `LICENSE`. It does not
relicense reference databases, books or third-party assets.
