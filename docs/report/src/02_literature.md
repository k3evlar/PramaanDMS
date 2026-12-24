# 2. Literature Survey

## 2.1 How sources were chosen and checked

The survey (`docs/LITERATURE.md`) covers 79 verified sources in twelve groups. Every source was found by search and then confirmed by opening a page with its title, authors and year:
- the publisher's page, a standards body, arXiv, the ACL Anthology, USENIX, the IETF RFC Editor or NIST; or
- the Crossref DOI record, where the publisher blocked automated access.

Thirteen more sources could not be fully confirmed. They are listed as unverified and are **not** cited. This chapter summarises the groups that matter most for the design. Numbers in brackets refer to the reference list at the end of the report.

## 2.2 Exact hashes, signatures and timestamps

**What they are:**
- **SHA-256** [2] is the standard exact-file fingerprint.
- **HMAC** [3] adds a secret key to a hash, so that only the key holder can make or check the fingerprint.
- **AES-GCM** [4] encrypts data and also detects any change to the encrypted bytes.
- **Ed25519** [5, 47] is a fast, modern signature scheme.
- **RFC 3161** [6] timestamps let a time authority sign a statement that some data existed at a given time. This idea goes back to linked timestamping [7].

**What they give:** strong guarantees for **exact bytes**.

**What they do not give:** none of them tolerates a rescan or a photo, and none explains a difference. Pramaan uses all of them, but only where exact bytes are what matters:
- SHA-256 for the Identical verdict and the intake seal;
- HMAC for the field fingerprints;
- AES-GCM for storage;
- Ed25519 and RFC 3161 for seals and reports.

## 2.3 Similarity and perceptual hashing

**Fuzzy hashes.** ssdeep [8] and TLSH [10] compare files byte by byte and give a similarity score. An evaluation of forensic similarity hashes [9] shows how such tools should be benchmarked. These tools work on digital files. A phone photo of a printout shares almost no bytes with the PDF it came from. So they cannot link the two, as our baseline results confirm (section 10.5).

**Perceptual hashes.** Perceptual image hashing, such as the DCT pHash benchmarked in [11], fingerprints how an image *looks*, so it survives compression and small changes. Recent work shows weaknesses:
- perceptual hashes can be manipulated on purpose [12];
- learned perceptual hashes such as NeuralHash can be broken [13].

These results motivate two design choices:
- a whole-page pHash is only a baseline in this project;
- the visual check (V) is applied only to stamp and signature regions, next to exact checks on the text.

## 2.4 Learning to hash and contrastive learning

**Binary codes.** SimHash-style random projections turn vectors into bit codes compared by Hamming distance [14]. "Semantic hashing" [15] learns such codes so that similar documents get similar codes. A survey of learning to hash [16] places triplet-trained hashes among these methods. Simultaneous feature learning and hash coding with a triplet loss [17] is the main precedent for training binary codes this way.

**Contrastive and metric learning:**
- Contrastive loss [48] learns to ignore chosen changes.
- Triplet loss with hard examples is standard since FaceNet [18].
- Sentence-BERT [19] shows how to turn a BERT-style encoder into a sentence embedder trained with pairs and triplets.
- SimCSE [20] uses contradictions as hard negatives. This is close to our use of minimally edited text (for example, an added "not") as negatives.

Pramaan's narrative hash (N) applies these ideas to a new goal: ignore OCR noise and capture artefacts, but separate small legal wording edits.

## 2.5 Indic language models and OCR

**Language model.** MuRIL [21] is a BERT-style encoder trained on English and Indian languages, under a licence that allows commercial use. Pramaan uses it as the base of both trained models. This also gives a path to Hindi documents later.

**OCR.** PP-OCR [22] is a lightweight OCR system. Tesseract [23] is the classic open-source engine. Both were benchmarked on our own dataset before PP-OCRv5 was chosen (section 5.4).

**Legal text.** LEGAL-BERT [35] shows that domain adaptation matters for legal text. Named entity recognition on Indian court judgments [36] is the closest prior work to our field tagger.

## 2.6 Document forgery detection

One line of work finds edited text regions in a single document image, for example robust tampered-text detection with a new dataset [24]. These methods look for pixel-level traces of editing. They do not compare against a known original, and they report a region, not a legal field.

Closer to this project:
- **OCR stability for hybrid document security** [25] states the rescan-versus-edit problem directly, and reports that OCR alone is not stable enough to decide it.
- **A perceptual hashing algorithm for hybrid document security** [26] is the direct precedent for our stamp and signature region hashes.
- **Two-level QR codes for printed document authentication** [27] are prior work on QR-based checking of paper documents.

## 2.7 Chain of custody and tamper-evident logs

**Chain-of-custody systems.** Frameworks for digital chain of custody [29] and blockchain-based custody systems such as Forensic-chain [28] aim to keep a record of who handled evidence that cannot be quietly changed. General research on digital forensics [49] and NIST guidance on evidence preservation [50] set the context.

**Tamper-evident logs:**
- Merkle hash trees [32] are the basis of **Certificate Transparency** [30, 31]. It is a public, append-only log with signed tree heads, inclusion proofs and consistency proofs.
- Secure audit logs [34] use hash chains.
- Efficient tamper-evident logging [33] shows how an untrusted log keeper can be held to account.

Pramaan uses the Certificate Transparency design for its custody log, instead of a blockchain. This gives the same "history cannot be secretly rewritten" property without running a distributed network. It works because:
- signed tree heads are exported outside the system;
- inclusion proofs can be checked offline.

## 2.8 Indian systems and standards

**Indian systems.** CCTNS (the Crime and Criminal Tracking Network and Systems), ICJS (the Inter-operable Criminal Justice System) and e-Sakshya are national systems for police records, data exchange and evidence capture [45, 46]. The public sources describe record keeping and data sharing. They do not describe how a paper or photo copy of a document is checked against its original.

**Process standards.** ISO/IEC 27037 [37] and NIST SP 800-86 [38] give process guidance for handling digital evidence. They do not give a method for checking a printed copy.

**The law.** BSA Section 63 [40] refers to hash values for electronic records, but says nothing about printed copies or explaining changes.

## 2.9 The research gap

Table: What existing approaches offer (from the cited sources)

| Approach | Ignores format and capture changes | Catches small content edits | Explains what changed | Verifies without the original | Resists insider log tampering |
|---|---|---|---|---|---|
| Cryptographic hashes, HMAC, signatures, timestamps | No | Yes | No | Partly (needs the exact file) | No |
| Fuzzy and similarity hashes (ssdeep, TLSH) | No | Partly (a score, not a detector) | No | Partly | No |
| Perceptual image hashes | Yes | Partly (small text edits barely move the hash) | No | Partly | No |
| Semantic hashing and sentence embeddings | Partly (needs OCR first) | No (designed to ignore small differences) | No | Partly | No |
| OCR-based hybrid document security | Partly | Partly | No | Partly | No |
| Document image forgery detection | Partly | Yes, when the edit leaves visual traces | Partly (a region, not a field) | Yes (single image) | No |
| Evidence management and blockchain custody | No | No | No | No | Partly |
| Transparency and tamper-evident logs | No | No | No | No | Yes |
| **Pramaan DMS (this work)** | **Yes** | **Yes** | **Yes (field, values and place)** | **Yes (QR-sealed copy)** | **Yes (Merkle log, exported tree heads)** |

"No" means the cited sources do not show this property. It does not prove a method can never have it. The Pramaan row is what the system was built to do. How well it does so is measured in Chapter 10.

> **The gap:** none of the approaches in the cited sources both ignores capture changes and catches small content edits while naming the changed legal field. None links document verification to a tamper-evident custody log that shows when a change happened and who had access. Pramaan is built to close this gap.
