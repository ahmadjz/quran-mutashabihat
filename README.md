# Quran mutashabihat

Mutashabihat are Quran passages with similar wording that can be confused during memorization.
This independently curated dataset gives 839 reviewed entries from eight works and a
memorizer, with Quran coordinates, full ayah text, selected words, and precise source citations.
It is not exhaustive.

## Download

- **[Download folder](export/)** — version **11** of the portable dataset, usable without QUL.
- **[Browse tables by surah](export/csv/)** — small CSV files that open as tables on GitHub.
  An entry is filed under its lowest member surah, so its rows may include other surahs too.
  Read any numbered parts in order.
- **[Combined spreadsheet CSV](export/mutashabihat.csv)** — all 2,655 passage rows. Use GitHub's
  **Download raw file** button; the combined file is too large for GitHub's table preview.
- **[Portable JSON](export/mutashabihat.json)** and its **[schema](export/schema.json)** — full
  ayahs, word IDs, exact selected tokens, citations, evidence for differing-word claims, and
  explanations with their ayah scopes.
- **[GitHub releases](https://github.com/ahmadjz/quran-mutashabihat/releases)** — published versions
  attach the same JSON, combined CSV, schema, and [Tanzil notice](export/LICENSE-TANZIL.txt).

The Quran text comes from [Tanzil Project](https://tanzil.net), Uthmani 1.1 and Simple Clean 1.1.
Read the [licence split](#licence) before redistributing it.

## A spreadsheet example

One row represents one ayah within an entry. The source citations are shortened here. These selected columns describe a passage in
[surah table 112](export/csv/112.csv):

| entry_id | surah | ayah | ayah_text_uthmani | similar_words | differing_words | sources |
| --- | ---: | ---: | --- | --- | --- | --- |
| burhan-ikhlas-divine-name | 112 | 2 | ٱللَّهُ ٱلصَّمَدُ | ٱللَّهُ ٱلصَّمَدُ | | البرهان — p. 257, item 588, Shamela 3580 page 195 · فتح الرحمن — p. 632, Shamela 9086 page 630 |

`similar_words` identifies the passage included in the relationship. It can include differing
words too. An empty `differing_words` cell means **no differing-word claim is recorded**; it does
not assert that the passages are identical. `…` separates disjoint selected ranges.

## Open the CSV in a spreadsheet

Download the CSV rather than copying the GitHub preview. It uses **UTF-8 with BOM**, comma
separators, and double-quote text delimiters. Surah and ayah are separate numbers, so an ayah key
such as `12:11` cannot turn into a spreadsheet time.

- **Excel:** Data → From Text/CSV → choose UTF-8 and comma. Choose Transform Data; remove any
  automatic Changed Type step. Set `surah` and `ayah` to Whole Number and all other columns to
  Text before loading. This also protects range strings such as `3-4` from date conversion.
- **Google Sheets:** File → Import → Upload, select comma as separator, and turn off
  **Convert text to numbers, dates, and formulas**. Surah/ayah import as decimal integer strings;
  convert those two columns to numbers if needed.
- **LibreOffice Calc:** choose Unicode (UTF-8), comma, and `"` as text delimiter. Turn off
  **Detect special numbers** and **Evaluate formulas**. Select Text for every column except
  `surah` and `ayah`, which use Standard. A headless import proof is documented in
  [MAINTAINING.md](MAINTAINING.md#spreadsheet-import-proof).

The [field guide](docs/format.md) explains every column, the JSON format, and word numbering.

## Coverage and review

All entries are `verified`. This means that the cited inclusion and coordinates were reviewed;
it does not mean that an independent scholar has endorsed the dataset. The dataset is used by
[مصحف التثبيت (Thabit Mushaf)](https://mushaf.ahmadjz.tech/app).

| Source | Surviving IDs introduced | Total entries citing source |
| --- | ---: | ---: |
| درة التنزيل وغرة التأويل — al-Khatib al-Iskafi | 98 | 259 |
| البرهان في توجيه متشابه القرآن — al-Karmani | 166 | 417 |
| ملاك التأويل — Ibn al-Zubayr al-Gharnati | 66 | 360 |
| كشف المعاني في المتشابه من المثاني — Badr al-Din Ibn Jama'a | 31 | 279 |
| آيات متشابهات الألفاظ في القرآن الكريم وكيف التمييز بينها — al-Abbad | 294 | 393 |
| هداية المرتاب وغاية الحفاظ والطلاب في تبيين متشابه الكتاب — al-Sakhawi | 28 | 93 |
| فتح الرحمن بكشف ما يلتبس في القرآن — Zakariyya al-Ansari | 105 | 423 |
| توجيه المتشابه اللفظي في القرآن الكريم عند المفسرين — Reem al-Buhairi | 47 | 126 |
| Memorizer seed entries | 4 | 7 |

Each entry counts once per cited work. A comparison may keep another work’s ID when its ayahs
match or fit within a larger group. The [version 11 merge report](reports/merge-release-11.json)
maps 1,012 retired IDs, including 226 from version 10, to their surviving entries. It also lists
87 partial overlaps that remain separate.

Version 11 adds four works and brings the total to 3,353 explanations, including 527 from
فتح الرحمن. Each explanation is attached to the ayahs it covers. When a comparison belongs to
several larger groups, the same explanation can appear in more than one entry. The three other
new works contribute comparisons and citations only.

The [version 10 report](reports/merge-release-10.json) and [release notes](docs/release-10.md)
document the first four books’ explanation coverage, exclusions and quotation corrections.

Release 9 folds 290 IDs into final targets, including 10 IDs from release 8. The merge
reports for [release 9](reports/merge-release-9.json) and [release 8](reports/merge-release-8.json)
map every retired ID to its surviving entries. Marked passages, differing words, evidence and
distinct notes from every contributing entry are retained.

## Sources and editions

- **درة التنزيل وغرة التأويل**, al-Khatib al-Iskafi: تحقيق محمد مصطفى آيدن، first edition,
  جامعة أم القرى، ١٤١٨ هـ. Citations include volume, printed page, and Shamela page ID.
- **البرهان في توجيه متشابه القرآن** (also titled **أسرار التكرار في القرآن**), al-Karmani:
  تحقيق عبد القادر أحمد عطا، دار الفضيلة. Citations include printed page, item number,
  and Shamela page ID.
- **ملاك التأويل القاطع بذوي الإلحاد والتعطيل في توجيه المتشابه اللفظ من آي التنزيل**,
  Ibn al-Zubayr al-Gharnati: حواشي عبد الغني محمد علي الفاسي، دار الكتب العلمية.
  Citations include volume, printed page, item number, and Shamela page ID.
- **كشف المعاني في المتشابه من المثاني**، بدر الدين محمد بن إبراهيم بن جماعة،
  تحقيق د. عبد الجواد خلف، دار الوفاء، المنصورة، الطبعة الأولى، 1410هـ / 1990م.
  Citations include printed pages and [Shamela book 1403](https://shamela.ws/book/1403) page IDs.
- **آيات متشابهات الألفاظ في القرآن الكريم وكيف التمييز بينها**، عبد المحسن بن حمد العباد البدر،
  دار الفضيلة، الرياض، الطبعة الأولى، ١٤٢٣ هـ / ٢٠٠٢ م. [Shamela 10901](https://shamela.ws/book/10901).
- **هداية المرتاب وغاية الحفاظ والطلاب في تبيين متشابه الكتاب**، علم الدين السخاوي،
  تحقيق وشرح عبد القادر الخطيب الحسني، دار الغوثاني ودار الفكر. [Shamela 9831](https://shamela.ws/book/9831).
- **فتح الرحمن بكشف ما يلتبس في القرآن**، زكريا الأنصاري، تحقيق محمد علي الصابوني،
  دار القرآن الكريم، بيروت، الطبعة الأولى، ١٤٠٣ هـ / ١٩٨٣ م. [Shamela 9086](https://shamela.ws/book/9086).
- **توجيه المتشابه اللفظي في القرآن الكريم عند المفسرين، دراسة في تفسيري الرازي والألوسي**،
  ريم عبد الفتاح مصطفى البحيري، رسالة ماجستير، كلية الآداب، جامعة المنوفية.
  [Shamela 935](https://shamela.ws/book/935).

Other references used for comparison and tooling:

- [Waqar144/Quran_Mutashabihat_Data](https://github.com/Waqar144/Quran_Mutashabihat_Data), a CC0 list
  of ayah-level relationships.
- [Quranic Universal Library (QUL)](https://qul.tarteel.ai/), including its word locations and lists.
  Its databases, archives, fonts, and extracted lists remain outside this repository. Validation
  uses the bundled Tanzil text; a private QUL table is an optional maintainer cross-check.

## Developers and corrections

To propose a relationship or correction, open an issue and cite the book, edition, and precise
location or another checkable source. See [MAINTAINING.md](MAINTAINING.md) to add books, validate,
build, and release. [CITATION.cff](CITATION.cff) supplies citation metadata.
New books are authored once in `data/`; one build updates both the app dataset and these portable
downloads.

The app's coordinate-only file keeps its existing schema and `qul-v4-hafs` word system. Its
published pointer is [version.json](https://mushaf.ahmadjz.tech/datasets/mutashabihat/version.json).
That service is separate from the portable GitHub downloads.

## Licence

Our relationship data, citations, editorial notes, and code are dedicated to the public domain
under [CC0](LICENSE). **Tanzil Quran text is CC BY 3.0 with verbatim-only terms; it is not CC0.**
Credit [Tanzil Project](https://tanzil.net), link to it, keep its notices with redistributed text,
and do not change the Quran text. The portable JSON embeds the complete notices. In every CSV,
the first data row's `text_source` cell contains both complete notices; other rows keep the short
credit. Keep [LICENSE-TANZIL.txt](export/LICENSE-TANZIL.txt) with redistributed CSVs too.
Source files retain their original notices; [provenance and hashes](third_party/tanzil/README.md)
are included. Author quotations have their own rights status and are attributed to the cited edition. Cited books and QUL assets are not relicensed by this project.
