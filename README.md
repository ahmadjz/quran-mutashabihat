# Quran mutashabihat

An independently curated dataset of Quran passages that a memorizer may confuse because of their similar wording. Instead of generating matches automatically, it records reviewed relationships from classical books and a memorizer, with Quran coordinates and precise citations. It is not exhaustive. The dataset is used by [مصحف التثبيت (Thabit Mushaf)](https://mushaf.ahmadjz.tech/app).

## At a glance

All 701 entries are `verified`. “Verified” means that the cited inclusion and coordinates were reviewed; it does not mean that an independent scholar has endorsed the dataset.

| Source | Entries introduced | Total entries citing source |
| --- | ---: | ---: |
| درة التنزيل وغرة التأويل — al-Khatib al-Iskafi | 288 | 288 |
| البرهان في توجيه متشابه القرآن — al-Karmani | 271 | 459 |
| ملاك التأويل — Ibn al-Zubayr al-Gharnati | 135 | 393 |
| Memorizer seed entries | 7 | 7 |

The larger totals include a book as an additional source for an existing entry with the same set of ayahs: 188 such citations for *al-Burhan* and 258 for *Milak al-Ta'wil*.

## Download

The current release pointer is [`version.json`](https://mushaf.ahmadjz.tech/datasets/mutashabihat/version.json). It is served with `no-store` and gives the release `version`, a relative `url`, its `sha256`, and its byte count. For example:

```sh
base=https://mushaf.ahmadjz.tech/datasets/mutashabihat
url=$(curl -fsS "$base/version.json" | jq -r .url)
curl -fsSLo mutashabihat.json "$base/$url"
```

The downloaded file contains `schema`, `version`, `word_system`, the verified `entries`, a `by_word` index from ayah word cells to entry IDs, and a `by_surah` index from surahs to entry IDs.

## Example entry

This short pair is copied from `data/089.json`:

```json
{
  "id": "burhan-fajr-trial",
  "kind": "pair",
  "status": "verified",
  "sources": [
    {
      "id": "burhan",
      "type": "book",
      "ref": "الكرماني، البرهان في توجيه متشابه القرآن (أسرار التكرار في القرآن)، تحقيق عبد القادر أحمد عطا، دار الفضيلة",
      "locator": "p. 249, item 562; Shamela 3580 page 187"
    }
  ],
  "members": [
    {
      "ayah": "89:15",
      "ranges": [[1, 6]],
      "source_ids": ["burhan"],
      "diff": [[2, 2]],
      "diff_source_ids": ["burhan"],
      "diff_evidence": "P. 249 (Shamela 3580 page 187): The author explicitly identifies the omitted al-insan in the second clause."
    },
    {
      "ayah": "89:16",
      "ranges": [[1, 4]],
      "source_ids": ["burhan"]
    }
  ]
}
```

- `id` is the entry's stable identifier.
- `kind` is `pair` for exactly two related passages, `family` for a larger group, or `continuation` for passages whose continuations may be confused.
- `status` is `verified` or `candidate`; public releases contain only verified entries.
- `sources` holds the source ID and type, bibliographic reference, and exact locator.
- `members` lists the passages in the relationship.
- `ayah` is a `surah:ayah` coordinate.
- `ranges` gives the word cells belonging to the relevant passage.
- `source_ids` connects each member to the citations that support its inclusion.
- `diff` gives cells to highlight, but only when the cited author explicitly names the differing words. Here the counterpart has no `diff` cell because an omitted word has no cell there.
- `diff_source_ids` identifies which source supports the highlight.
- `diff_evidence` briefly records what that source says and where.
- `note` is an optional editorial clarification; this entry does not need one.

No full ayah text or book text is included. Entries contain only coordinates, relationship metadata, and citations such as volume, printed page, item number, or Shamela page ID.

## How positions work

`ranges` and `diff` are 1-based, inclusive word-cell indexes within each ayah, following [QUL](https://qul.tarteel.ai/)'s `qul-v4-hafs` word locations. A cell containing multiple tokens, such as `يا ايها`, counts as one cell, and ayah-number cells are excluded. Consumers therefore need their own compatible Quran word table or text assets to render the passages and highlights.

The QUL word table used for validation is not in this repository because of its licence. A checkout alone is not enough to perform coordinate validation; maintainers must supply the table separately.

## Sources and editions

- **درة التنزيل وغرة التأويل**, al-Khatib al-Iskafi: تحقيق محمد مصطفى آيدن، first edition, جامعة أم القرى، ١٤١٨ هـ. Citations include volume, printed page, and Shamela page ID.
- **البرهان في توجيه متشابه القرآن** (also titled **أسرار التكرار في القرآن**), al-Karmani: تحقيق عبد القادر أحمد عطا، دار الفضيلة. Citations include printed page, item number, and Shamela page ID.
- **ملاك التأويل القاطع بذوي الإلحاد والتعطيل في توجيه المتشابه اللفظ من آي التنزيل**, Ibn al-Zubayr al-Gharnati: حواشي عبد الغني محمد علي الفاسي، دار الكتب العلمية. Citations include volume, printed page, item number, and Shamela page ID.

Other references used for comparison and tooling:

- [Waqar144/Quran_Mutashabihat_Data](https://github.com/Waqar144/Quran_Mutashabihat_Data), a CC0 list of ayah-level relationships.
- [Quranic Universal Library (QUL)](https://qul.tarteel.ai/), including its word locations and lists. Its databases, archives, fonts, and extracted lists remain outside this repository.

## Contributing and corrections

To propose a relationship or correction, open an issue and cite the book, edition, and precise location or another checkable source. For the file format, local validation, builds, and release process, see [MAINTAINING.md](MAINTAINING.md).

## Licence

This project's own material is dedicated to the public domain under [CC0](LICENSE). CC0 does not apply to the cited books, QUL data, or any other third-party assets.
