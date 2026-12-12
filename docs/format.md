# Field guide

Use the [CSV tables](../export/csv/) for reading and spreadsheets, and
[portable JSON](../export/mutashabihat.json) when you need every source reference and evidence note.
Both contain only verified entries. Authoring files in `data/` may also contain candidates,
which are validated but excluded from both outputs.

## CSV columns

Columns appear in this order. A row is one member ayah within one entry. The same ayah can occur
in several entries, so use `entry_id`, `surah`, and `ayah` together to identify a row.

| Column | Meaning |
| --- | --- |
| `entry_id` | Relationship ID; retained on the surviving entry, retired when consolidated into another entry (see merge reports). |
| `kind` | `pair` (two passages), `family` (a larger group), or `continuation`. |
| `surah` | Surah number as a decimal integer, 1–114. |
| `ayah` | Ayah number within that surah, as a decimal integer. |
| `ayah_text_uthmani` | Exact full Uthmani text field from Tanzil 1.1. |
| `ayah_text_plain` | Exact full Simple Clean field from Tanzil 1.1, for searching. |
| `similar_words` | Exact Uthmani tokens from membership ranges, joined by spaces; ` … ` separates disjoint ranges. This includes any differing words. |
| `differing_words` | Exact tokens explicitly identified as differing by a cited source; empty when no claim is recorded. |
| `sources` | Supporting sources: short book title — full locator. Multiple sources are separated by a spaced vertical bar. See the README for editions and JSON for complete citations. |
| `note` | Optional editorial note for the entry. |
| `word_ranges` | Inclusive 1-based word-cell intervals, e.g. `3-4` or `1-3;6-6`. |
| `diff_ranges` | Differing-word intervals in the same format; empty when no claim is recorded. |
| `text_source` | Tanzil credit, version, licence, and notice-file reference. The first data row in each CSV also embeds both complete unchanged notices in this quoted multiline cell. |

There are no JSON-encoded cells. The CSV has a header, UTF-8 BOM, comma delimiters, standard
double-quote escaping, and CRLF record endings. Quoted cells may contain line breaks.
The first-row notice cell ends with a sidecar-reference line, keeping both unchanged notices'
final newlines inside the cell when importing into Calc.
The release version is in JSON and the README; public CSV rows are all verified.
Sources on a row support that member's inclusion or its differing-word claim.

The combined CSV and the union of per-surah CSV rows are equal except for each file's first-row
notice placement, including duplicate ayahs in different entries. Each entry is filed once under
its lowest member surah, matching `data/NNN.json`.
Each per-surah file is below 512,000 bytes for GitHub's table renderer. The build refuses an
oversized per-surah file and reports its size without truncating rows.

## Portable JSON

The standalone [schema](../export/schema.json) describes the complete file. Its envelope contains:

- `schema`: `mutashabihat-portable-v1`, independent of the app schema and authoring schema.
- `version`: the same positive integer release number as the app build.
- `word_system`: `qul-v4-hafs`, identifying the compatible cell coordinates. No QUL DB is needed.
- `tanzil`: `uthmani` and `plain` provenance objects, each with name, version, source URL,
  download URL/options, SHA-256, licence URL, and the complete original copyright notice.
- `entries`: verified authoring entries enriched with full ayah text and selected word records.

Original entry fields are `id`, `kind`, `status`, `sources`, `members`, and optional `note`.
Each source has `id`, `type` (`book`, `memorizer`, or `list`), `ref` (bibliographic reference),
and `locator` (edition-specific page/item information).

Original member fields are `ayah` (`surah:ayah`), `ranges`, and `source_ids`. Optional `diff`
requires `diff_source_ids` and nonempty `diff_evidence`. Source-ID lists point to that entry's
sources. Every member retains its original fields and gains `ayah_text_uthmani`,
`ayah_text_plain`, and `passage_words`. A member with `diff` also gains `differing_words`.
Absence of `diff` means no differing-word claim, not identical wording.

Merge reports in `reports/` publish every retired ID and all final target IDs. Equal ayah sets
retain the lexically smallest ID; strict subsets retire into every compatible maximal superset.
Pair and family are compatible; continuation is separate. Only matching statuses merge.
Word ranges and differing-word cells are unioned without filling gaps; notes and source-labelled
evidence are deduplicated and joined. Citation identity is `(type, ref, locator)`: distinct
citations sharing an ID receive deterministic aliases, with all member references and evidence
labels remapped. CSV citations use book titles or full references, never opaque alias IDs.

Here is a complete example entry; the enclosing release supplies the Tanzil notices:

```json
{
  "id": "burhan-ikhlas-divine-name",
  "kind": "pair",
  "status": "verified",
  "sources": [{
    "id": "burhan",
    "type": "book",
    "ref": "الكرماني، البرهان في توجيه متشابه القرآن (أسرار التكرار في القرآن)، تحقيق عبد القادر أحمد عطا، دار الفضيلة",
    "locator": "p. 257, item 588; Shamela 3580 page 195"
  }],
  "members": [{
    "ayah": "112:1",
    "ranges": [[3, 4]],
    "source_ids": ["burhan"],
    "ayah_text_uthmani": "بِسْمِ ٱللَّهِ ٱلرَّحْمَـٰنِ ٱلرَّحِيمِ قُلْ هُوَ ٱللَّهُ أَحَدٌ",
    "ayah_text_plain": "بسم الله الرحمن الرحيم قل هو الله أحد",
    "passage_words": [
      {"id": "112:1:3", "word": 3, "tokens": ["ٱللَّهُ"]},
      {"id": "112:1:4", "word": 4, "tokens": ["أَحَدٌ"]}
    ]
  }, {
    "ayah": "112:2",
    "ranges": [[1, 2]],
    "source_ids": ["burhan"],
    "ayah_text_uthmani": "ٱللَّهُ ٱلصَّمَدُ",
    "ayah_text_plain": "الله الصمد",
    "passage_words": [
      {"id": "112:2:1", "word": 1, "tokens": ["ٱللَّهُ"]},
      {"id": "112:2:2", "word": 2, "tokens": ["ٱلصَّمَدُ"]}
    ]
  }]
}
```

## Word positions and text preservation

Ranges are **1-based, inclusive word-cell indexes**, not character offsets or Simple Clean
whitespace indexes. Word IDs are `surah:ayah:word`. `passage_words` lists all cells in the ranges;
`differing_words` lists only the evidenced `diff` cells, always within those ranges.
Never derive a supposedly identical passage by subtracting `diff` from `ranges`.

The mapping is derived from the pinned Tanzil Uthmani text:

1. Split into whitespace tokens and ignore standalone sign-only tokens from `ۖ ۗ ۘ ۙ ۚ ۛ ۜ ۞ ۩`.
   A sign attached to a word stays in that token.
2. Exclude the four-token basmala prefixed to ayah 1 of every surah except 1 and 9.
   Retain the numbered basmala at 1:1 and internal basmala text such as 27:30.
3. Group the two tokens `إِلْ` and `يَاسِينَ` at 37:130 into cell 3. This is the only exception.
4. Number the remaining cells contiguously from 1. Vocatives such as `يَـٰٓأَيُّهَا` are already
   single Uthmani tokens, even when compatible Imlaei tables display several tokens in one cell.

Full ayah fields preserve the exact source text, including prefixed basmalas and standalone signs.
The basmala appears in 112:1 above but is excluded from that ayah's word numbering.
Simple Clean is a separate untouched Tanzil edition used for whole-ayah search, not a generated
normalization. Excerpt tokens are copied unchanged; spaces and ellipses separate selections in CSV.
There is no bracketed or rewritten copy of an ayah.

## App output

`dist/mutashabihat.json` keeps app schema `1`, the release version, `word_system`, the original
verified `entries`, and `by_word`/`by_surah` indexes. It contains no Tanzil text. `dist/version.json`
contains schema/version, relative immutable URL, SHA-256, and byte count. Both remain byte-identical
to the previous builder for the same entries and release version. See [MAINTAINING.md](../MAINTAINING.md).

## Licences

The project's authored relationship metadata is [CC0](../LICENSE). Tanzil text is **CC BY 3.0 with
verbatim-only terms**, and its notices must accompany redistribution. Keep
[LICENSE-TANZIL.txt](../export/LICENSE-TANZIL.txt) with CSV copies. JSON and the first data row of
every CSV embed both complete notices.
[Tanzil provenance](../third_party/tanzil/README.md) records the source downloads and pinned hashes.
