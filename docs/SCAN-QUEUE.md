# PDF scan queue

Which hosted PDFs have pages with no usable text layer, so that a search or a screen reader finds
nothing on them. [`SCAN-QUEUE.csv`](SCAN-QUEUE.csv) has one row per PDF in a body's folder (164
files). Running OCR on these pages is a future task. Nothing has been scanned yet, and no published
file has changed.

- **Measured:** 2026-12-18, on commit `1c6a0ed`, before the files moved from `hearings/` to
  `council/` and `rabrc/`. Each row was then matched to the file's new path by its sha256, and every
  file matched.
- **Added 2026-12-26:** the 19 PDFs of the December 15, 2026 hearing, measured with the method below. The
  14 that are copies of files already listed keep those files' values.
- **Added 2026-12-29:** the 4 PDFs of the December 11, 2026 hearing, measured with the method below. All have
  good text. The two Stated Meeting agendas are the same file.
- **Kept current:** `python3 scripts/scan_queue.py check` fails, naming the file, when a PDF in a
  body's folder is missing from the CSV, when the CSV names a file that does not exist, or when a
  file has changed since it was measured. `scripts/test_scan_queue.py` runs it in CI, so a new body
  or meeting with PDFs needs its rows added.

## Buckets

`text_quality` sorts each file into one of four buckets:

| Bucket | Means |
|---|---|
| `none` | At least 90% of its pages need OCR: a scan with no text layer, or an image with only a caption as text |
| `partial` | Some pages need OCR, the rest have good text |
| `poor` | Has a text layer, but it is garbled (over 20 `(cid:)` or U+FFFD characters, or more than 20% of text pages under 50% dictionary words). No file is `poor` |
| `good` | Every page has usable text |

`ocr_pages` lists the pages that need OCR. Use it, not `pages_without_text`, which also counts
blank separator pages and short section dividers that have nothing to scan.

## Counts

| Bucket | Council files | RABRC files | All files |
|---|---|---|---|
| none | 4 | 3 | 7 |
| partial | 11 | 0 | 11 |
| poor | 0 | 0 | 0 |
| good | 114 | 32 | 146 |
| **Total** | 129 | 35 | 164 |

The 164 files have 92 different contents. Legistar attaches the same testimony packet, agenda or
minutes to every bill heard that day, so some files are byte-identical copies (`dup_count`). Scan one
copy and use the result for the others with the same `sha256`. Counted once each, 95 pages need OCR:
62 in Council files and 33 in RABRC files.

## Priority

1. **RABRC waiver determinations**, scanned with no text layer:
   `rabrc/2021-12-10/documents/December-10-2021-Waiver-determination.pdf` (13 pages) and
   `rabrc/2024-12-13/documents/Decemer-13-2024-waiver-determination.pdf` (16 pages). They record
   what the commission decided, and the RABRC page's table of reports reviewed cites them.
2. **Reinvent Albany's 2018 testimony to the RABRC**, `rabrc/documents/Reinvent-Albany-Testimony.pdf`
   (4 pages, scanned).
3. **Scanned agency and advocate testimony in Council packets.** The March 2, 2026 packet
   (`council/2026-03-02-technology-facial-recognition-technology-collection/legistar/t2026-1164-hearing-testimony.pdf`
   and its 2 copies): pages 1 to 3 (OTI), 6, 9, 10 and 46 to 83 (NYCLU). The April 29, 2026 packet
   (`council/2026-04-29-technology-protections-against-harassment-digital/legistar/res-0099-2026-hearing-testimony-4-29-26.pdf`
   and its 7 copies): pages 1 to 6 (ENDGBV).
4. **Four infographic exhibits** from October 5, 2026
   (`council/2026-10-05-committee-of-the-whole-ai/legistar/t2026-2573-exhibit-2.pdf` to `-5.pdf`),
   one page each. Only their caption is text. A written description may serve readers better than OCR.
5. **Last: handwritten appearance cards**, pages 86 to 90 of the March 2 packet and pages 23 to 25 of
   the April 29 packet. They carry members of the public's personal details. Decide how to handle
   those details before any text from them is published.

Three stated-meeting minutes files (15 copies) have good text, but some content is an image: a chart on
one page each (January 29, 2026, page 12; February 12, 2026, page 34) and zoning maps (February 24, 2026,
pages 75, 111, 112 and 121, among others). `has_images_with_text_likely` marks them.

## Method

- Tools: poppler's `pdfinfo`, `pdffonts`, `pdftotext -layout`, `pdfimages -list` and `pdftoppm`.
- For each page: the count of non-space characters, and the share of the page the largest image
  covers (from its pixel size and ppi in `pdfimages -list`).
- A page needs OCR when it has fewer than 50 characters and an image covering at least 30% of the
  page, or fewer than 150 characters and an image covering at least 80% (an infographic with a
  caption).
- 17 pages across the buckets were rendered and looked at by eye to check the rule: blank transcript
  pages, deck dividers, an exhibit divider, scanned testimony, appearance cards, an infographic and a
  chart.
- No file was encrypted, and pdfinfo opened every file.
- An AI assistant ran the measurement for BetaNYC. BetaNYC staff have not reviewed the rows.
