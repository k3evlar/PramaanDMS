# Legal text check (automated, 2026-11-25)

This check replaces the "open the official text" step that `docs/CITATION_CHECK.md` left to a person, as far as a machine can. It is **not** a person's sign-off. A team member can still confirm it by opening the same PDFs.

## Method

- The official MHA PDFs refuse automated downloads (HTTP 403). The Internet Archive keeps byte copies of those same files. The copies below were downloaded from the archive on 2026-11-25.
- The text was extracted with pypdfium2, and each section and subsection was found by its number and read.
- Nothing here interprets the law. The check only confirms that each number exists and that its text matches the offence the dataset generator uses it for (`ml/data/generator/generate.py`, `SCENARIO_SECTIONS` and `SECTION_POOL`).

| Act | Archived copy of | SHA-256 of the file read | Pages |
|---|---|---|---|
| Bharatiya Nyaya Sanhita, 2023 | `https://www.mha.gov.in/sites/default/files/2024-04/250883_english_01042024.pdf` (archive capture 2025-03-11) | `c9da896e7a16c481a46235789f74f545b7a9ed7f3a5c8049d0b1b9252c6731f4` | 102 |
| Bharatiya Sakshya Adhiniyam, 2023 | `https://www.mha.gov.in/sites/default/files/2024-04/250882_english_01042024_0.pdf` (archive capture 2025-05-03) | `13e2b6eb66add222c7262ccaa0b08d58e48ca22cdf0953f6541123ef039de239` | 47 |
| Bharatiya Nagarik Suraksha Sanhita, 2023 | `.../250884_2_english_01042024.pdf` | not checked: the archive also holds only a 403 page | |

## BNS sections used by the dataset

| Section | Text found (opening words, shortened) | Dataset use | Result |
|---|---|---|---|
| 3(5) | "When a criminal act is done by several persons in furtherance of the common intention of all ..." | common intention | Matches |
| 115(2) | "... except in the case provided for by sub-section (1) of section 122 voluntarily causes hurt, shall be punished ... one year ..." | assault | Matches |
| 117(2) | "... except in the case provided for by sub-section (2) of section 122, voluntarily causes grievous hurt, shall be punished ... seven years ..." | section pool | Matches |
| 118(1) | "... voluntarily causes hurt by means of any instrument for shooting, stabbing or cutting ..." | section pool | Matches |
| 125(a) | Section 125: act endangering life or personal safety; "(a) where hurt is caused ..." | road accident | Matches |
| 281 | "Whoever drives any vehicle, or rides, on any public way in a manner so rash or negligent as to endanger human life ..." | road accident | Matches |
| 303(2) | "Whoever commits theft shall be punished ... three years ..." | vehicle and mobile theft | Matches |
| 304(2) | "Whoever commits snatching, shall be punished ... three years ..." | chain snatching | Matches |
| 305 | "Whoever commits theft (a) in any building, tent or vessel used as a human dwelling ..." | house theft, shop burglary | Matches |
| 309(4) | "Whoever commits robbery shall be punished with rigorous imprisonment ... ten years ..." | section pool | Matches |
| 316(2) | "Whoever commits criminal breach of trust shall be punished ... five years ..." | breach of trust | Matches |
| 318(4) | "Whoever cheats and thereby dishonestly induces the person deceived to deliver any property ..." | cheating, UPI fraud | Matches |
| 319(2) | "Whoever cheats by personation shall be punished ... five years ..." | cheating, UPI fraud | Matches |
| 324(4) | "Whoever commits mischief and thereby causes loss or damage to the amount of twenty thousand rupees and more but less than one lakh ..." | section pool | Matches |
| 329(3) | "Whoever commits criminal trespass shall be punished ... three months ..." | criminal trespass, land intimidation | Matches |
| 331(4) | "Whoever commits lurking house-trespass or house-breaking after sunset and before sunrise, in order to the committing of any offence punishable with imprisonment ..." | house theft, shop burglary | Matches |
| 351(2) | "Whoever commits the offence of criminal intimidation shall be punished ... two years ..." | assault, trespass, land intimidation | Matches |
| 352 | "Whoever intentionally insults in any manner, and thereby gives provocation ... to break the public peace ..." | assault | Matches |

Also confirmed: 303 is theft, 304 is snatching, and 351 is criminal intimidation (the rows `docs/CITATION_CHECK.md` marked as secondary only).

Not checked here: the commencement date (1 July 2024, notification S.O. 850(E)). It is in a separate gazette notification, not in the Act's text. It stays "confirmed by secondary sources" in `docs/CITATION_CHECK.md`.

## BSA section 63

- **Section 63(1)** opens: "Notwithstanding anything contained in this Adhiniyam, any information contained in an electronic record which is printed on paper, stored, recorded or copied in optical or magnetic media or semiconductor memory ...". This confirms section 63 is the admissibility of electronic records.
- **The Schedule's certificate forms** ask for the record's "HASH value/s", obtained through one of these algorithms: "SHA1: SHA256: MD5: Other". This supports the project's statement that the certificate includes hash values (SECURITY_FORENSICS.md Part A). The project still generates only **drafts** for officer review.

## Commencement of BNS, BNSS and BSA (Phase 25)

Checked on 2026-12-01 from the Gazette of India Extraordinary notifications, all dated 23 February 2024. They were read from Internet Archive byte copies of the MHA PDFs (captures of 2025-05-03). Used by the backdating rules (`app/investigate/law_dates.json`, D213).

| Act | Notification | Start | Exception | File SHA-256 | Source |
|---|---|---|---|---|---|
| Bharatiya Nyaya Sanhita, 2023 | S.O. 850(E) | 1 July 2024 | "except the provision of sub-section (2) of section 106" | `dfcd5df23fb711f2996959b13ee6ff6bd32ed38be1e1f2d1c820cbba86e2a8c9` | [archive copy](https://web.archive.org/web/20250503155052id_/https://www.mha.gov.in/sites/default/files/BhartiyaNyayaSanhita_24022024.pdf) |
| Bharatiya Nagarik Suraksha Sanhita, 2023 | S.O. 848(E) | 1 July 2024 | "the provisions of the entry relating to section 106(2) of the Bharatiya Nyaya Sanhita, 2023, in the First Schedule" | `0db8a86a0cf41fbf5ee304ee84b8b145da0bd523af510baf351d79d051ef657d` | [archive copy](https://web.archive.org/web/20250503155053id_/https://www.mha.gov.in/sites/default/files/BharatiyaNagarikSurakshaSanhita_24022024.pdf) |
| Bharatiya Sakshya Adhiniyam, 2023 | S.O. 849(E) | 1 July 2024 | none | `fde9e9722eb4c01375525c2a30442903371913f4199b8cef1d031535d88228e7` | [archive copy](https://web.archive.org/web/20250503155047id_/https://www.mha.gov.in/sites/default/files/BharatiyaSakshyaAdhiniyam_24022024.pdf) |

The BNS notification reads: "the Central Government hereby appoints the 1st day of July, 2024 as the date on which the provisions of the said Sanhita, except the provision of sub-section (2) of section 106, shall come into force."

`TODO: verify`: these were not compared with a live official download. Whether BNS 106(2) was brought into force later was not searched.

## What is still open

- **A person's confirmation.** The sign-off lines in `docs/CITATION_CHECK.md` stay blank until a team member opens these files.
- **BNSS.** It could not be read: neither the MHA site nor the archive served the file.
- **The other 5 government pages** that refused automated access (CCTNS, ICJS, e-Sakshya and the two Acts above) are descriptive references, not facts the system relies on.
