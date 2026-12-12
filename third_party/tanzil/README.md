# Tanzil Quran text 1.1

These two files are verbatim downloads from [Tanzil Project](https://tanzil.net),
downloaded on 2026-12-12. Their complete original copyright blocks remain in place.
The Quran text is **CC BY 3.0, with Tanzil's verbatim-only terms**, and is not CC0.
Credit Tanzil Project, link to tanzil.net, retain its notices, and do not change the text.
See the notices at the ends of the files and the
[licence](https://creativecommons.org/licenses/by/3.0/).

| File | SHA-256 |
| --- | --- |
| `quran-uthmani.txt` | `7f30c647331a61100ebf24a80507dc0fcdd9f2df97f1312b5b2dfcb982a7f326` |
| `quran-simple-clean.txt` | `1862ee63c70fbfc6285e0bb0b9587b89beb5b7891109a4d543d9d2cf8283e8c8` |

Download URLs (the other options are identical for both text types):

- [Uthmani](https://tanzil.net/pub/download/index.php?marks=true&sajdah=true&rub=true&tatweel=true&quranType=uthmani&outType=txt-2&agree=true)
- [Simple Clean](https://tanzil.net/pub/download/index.php?marks=true&sajdah=true&rub=true&tatweel=true&quranType=simple-clean&outType=txt-2&agree=true)

Options: `marks=true`, `sajdah=true`, `rub=true`, `tatweel=true`,
`outType=txt-2`, `agree=true`. Each data line is `surah|ayah|text`.
The loader checks the pinned bytes before using either file. A future Tanzil update
requires an explicit hash update and a fresh exhaustive alignment check.

The word map uses Uthmani whitespace tokens, excluding standalone signs
`ۖ ۗ ۘ ۙ ۚ ۛ ۜ ۞ ۩` and the four-token basmala prefixed to ayah 1 of
surahs other than 1 and 9. The sole grouped-token exception is 37:130:
`إِلْ يَاسِينَ` occupies cell 3. Full ayah fields retain the original text,
including those prefixes and signs. Simple Clean supplies whole-ayah search text
only; its token indexes are not word-cell indexes.
