# Licences

Phase 2 deliverable. Every planned library, service, model and data source, with its licence.

Rule (CLAUDE.md, D18): no non-commercial licences. Copyleft (GPL, LGPL, MPL, AGPL) is allowed only when we use the component unmodified and the table says how. Source-available licences with use limits (BUSL, RSAL, SSPL, OpenRAIL with commercial limits) are blockers for anything we ship.

**How this was checked (16 October 2026).** Each licence was read from an authoritative page:
- the project's official repository LICENSE file (often through the GitHub licence API)
- the PyPI package metadata
- the Hugging Face model card metadata
- the official website

The page is listed in the Source column. Nothing is taken from memory. Rows marked "PyPI only" were confirmed from package metadata, because the LICENSE file could not be opened directly.

**Status values:**

| Status | Meaning |
|---|---|
| **Chosen** | Part of the product we build and demo |
| **Dev/test only** | Used in development, CI or tests; never shipped |
| **Evaluation only** | Used only to run research baselines; never shipped |
| **Alternative** | Allowed, kept as a fallback, not used now |
| **Rejected** | Not allowed or too risky; reason given |

## 1. Platform and backend

| Component | Licence (SPDX) | Commercial use | How we use it | Status | Source |
|---|---|---|---|---|---|
| FastAPI | MIT | yes | API framework | Chosen | https://github.com/fastapi/fastapi/blob/master/LICENSE |
| Pydantic | MIT | yes | Validation | Chosen | https://github.com/pydantic/pydantic/blob/main/LICENSE |
| Uvicorn | BSD-3-Clause | yes | ASGI server | Chosen | https://github.com/Kludex/uvicorn/blob/main/LICENSE.md |
| Starlette | BSD-3-Clause | yes | Web toolkit under FastAPI | Chosen | https://pypi.org/pypi/starlette/json |
| pydantic-settings | MIT | yes | Settings from environment variables | Chosen | https://pypi.org/pypi/pydantic-settings/json |
| httpx | BSD-3-Clause | yes | HTTP client for health checks | Chosen | https://pypi.org/pypi/httpx/json |
| boto3 | Apache-2.0 | yes | S3 client for SeaweedFS (Phase 5, D86) | Chosen | https://pypi.org/pypi/boto3/json |
| botocore | Apache-2.0 | yes | Pulled in by boto3 | Chosen | https://pypi.org/pypi/botocore/json |
| s3transfer | Apache-2.0 | yes | Pulled in by boto3 | Chosen | https://pypi.org/pypi/s3transfer/json |
| jmespath | MIT | yes | Pulled in by botocore | Chosen | https://pypi.org/pypi/jmespath/json |
| python-dateutil | BSD-3-Clause OR Apache-2.0 (dual licence, PyPI classifiers) | yes | Pulled in by botocore | Chosen | https://pypi.org/pypi/python-dateutil/json |
| six | MIT | yes | Pulled in by python-dateutil | Chosen | https://pypi.org/pypi/six/json |
| urllib3 | MIT | yes | HTTP library used by botocore | Chosen | https://pypi.org/pypi/urllib3/json |
| python-multipart | Apache-2.0 | yes | Multipart form parsing for uploads (Phase 5) | Chosen | https://pypi.org/pypi/python-multipart/json |
| opentelemetry-api | Apache-2.0 | yes | Pulled in by FastAPI | Chosen | https://pypi.org/pypi/opentelemetry-api/json |
| SQLAlchemy | MIT | yes | ORM | Chosen | https://github.com/sqlalchemy/sqlalchemy/blob/main/LICENSE |
| Alembic | MIT | yes | Migrations | Chosen | https://github.com/sqlalchemy/alembic/blob/main/LICENSE |
| psycopg 3 | LGPL-3.0-only | yes (copyleft conditions) | Unmodified library dependency | Chosen | https://github.com/psycopg/psycopg/blob/master/LICENSE.txt |
| PostgreSQL server | PostgreSQL | yes | Database, separate container | Chosen | https://www.postgresql.org/about/licence/ |
| Celery | BSD-3-Clause | yes | Background worker (JSON serializer only, D60) | Chosen | https://raw.githubusercontent.com/celery/celery/main/LICENSE |
| kombu | BSD-3-Clause | yes | Messaging library used by Celery | Chosen | https://pypi.org/pypi/kombu/json |
| redis (redis-py client library) | MIT | yes | Client for Valkey (same protocol); the client library is MIT, unlike the Redis server | Chosen | https://pypi.org/pypi/redis/json |
| Valkey | BSD-3-Clause | yes | Queue broker, separate container (D60) | Chosen | https://github.com/valkey-io/valkey/blob/unstable/COPYING |
| SeaweedFS | Apache-2.0 | yes | S3 object storage with Object Lock, separate container (D58) | Chosen | https://github.com/seaweedfs/seaweedfs/blob/master/LICENSE |
| OpenBao | MPL-2.0 | yes (copyleft conditions) | Key store, unmodified separate container (D57) | Chosen | https://github.com/openbao/openbao/blob/main/LICENSE |
| ClamAV | GPL-2.0 | yes (copyleft conditions) | Antivirus, unmodified separate `clamd` container, used over a socket, not linked | Chosen | https://github.com/Cisco-Talos/clamav/blob/main/COPYING.txt |
| nginx | BSD-2-Clause | yes | Reverse proxy and TLS | Chosen | https://github.com/nginx/nginx/blob/master/LICENSE |
| Docker Engine (moby) | Apache-2.0 | yes | Containers | Chosen | https://github.com/moby/moby/blob/master/LICENSE |
| Docker Compose | Apache-2.0 | yes | One-command run | Chosen | https://github.com/docker/compose/blob/main/LICENSE |
| RQ | BSD-2-Clause | yes | Queue library | Alternative | https://raw.githubusercontent.com/rq/rq/master/LICENSE |
| Redis server 7.4 | RSALv2 OR SSPLv1 | restricted | n/a | Rejected: source-available, not open source. Valkey used instead (D60) | https://redis.io/legal/licenses/ |
| Redis server 8.x | RSALv2 OR SSPLv1 OR AGPL-3.0 | yes only under AGPL-3.0 | n/a | Rejected: licence choice adds confusion; Valkey is a drop-in replacement | https://raw.githubusercontent.com/redis/redis/unstable/LICENSE.txt |
| MinIO server | AGPL-3.0 | yes (copyleft conditions) | n/a | Rejected: repository archived, "no longer maintained", no new community binaries or images (D58) | https://github.com/minio/minio/blob/master/LICENSE and README |
| HashiCorp Vault 1.15+ | BUSL-1.1 | restricted | n/a | Rejected: source-available with a competitive-use limit (D57) | https://raw.githubusercontent.com/hashicorp/vault/main/LICENSE |

## 2. Cryptography, authentication and time

| Component | Licence (SPDX) | Commercial use | How we use it | Status | Source |
|---|---|---|---|---|---|
| cryptography (pyca) 50.0.2 | Apache-2.0 OR BSD-3-Clause | yes | AES-256-GCM, Ed25519, HMAC, SHA-256. In `requirements.txt` from Phase 15 (Ed25519 for the model registry and the fingerprint record v2), with cffi 2.1.1 (MIT-0) and pycparser 3.12 (BSD-3-Clause) | Chosen | https://raw.githubusercontent.com/pyca/cryptography/main/LICENSE |
| argon2-cffi 25.1.0 | MIT | yes | Argon2id password hashing. In `requirements.txt` from Phase 16, with argon2-cffi-bindings 26.1.0 (MIT) | Chosen | https://github.com/hynek/argon2-cffi/blob/main/LICENSE |
| pyotp 2.10.0 | MIT | yes | TOTP second factor (Phase 16) | Chosen | https://raw.githubusercontent.com/pyauth/pyotp/main/LICENSE |
| SecLists `Passwords/Common-Credentials/10k-most-common.txt` | MIT | yes | Offline list of common passwords that new passwords are checked against (Phase 16, `app/auth/common_passwords.txt`, fetched 2026-11-12, SHA-256 starts 68782d6a) | Chosen | https://github.com/danielmiessler/SecLists/blob/master/LICENSE |
| SecLists `Passwords/Common-Credentials/xato-net-10-million-passwords-1000000.txt` | MIT | yes | First 5,000 entries with 12 or more characters, as an offline common-password list (Phase 22, `app/auth/common_passwords_12plus.txt`, fetched 2026-11-27, source SHA-256 424a3e03a17df0a2bc2b3ca749d81b04e79d59cb7aeec8876a5a3f308d0caf51) | Chosen | https://github.com/danielmiessler/SecLists/blob/master/LICENSE |
| rfc3161ng | MIT | yes | RFC 3161 time-stamp client | Rejected: needs pyasn1, pyasn1-modules, python-dateutil and requests, and the API image has none of them; asn1crypto alone is enough (D151) | https://raw.githubusercontent.com/trbs/rfc3161ng/master/LICENSE |
| asn1crypto 1.5.1 | MIT | yes | Reads and builds the DER of RFC 3161 requests, replies and tokens (`app/seal/`, Phase 19). No dependencies. The signature checks are done by `cryptography` | Chosen | https://github.com/wbond/asn1crypto/blob/master/LICENSE |
| OpenSSL (`openssl ts`, in the python:3.12-slim image) | Apache-2.0 | yes | Makes the time-stamp replies in the local test TSA container (`docker/tsa/`, Phase 19); no code of ours implements the CMS signing | Chosen | https://github.com/openssl/openssl/blob/master/LICENSE.txt |
| FreeTSA service | No licence or terms published | unclear | Optional public TSA through `docker/compose.freetsa.yml`, off by default; URL is configuration (D64, Phase 19). Not tried in Phase 19 | Chosen (demo only, off by default) | https://freetsa.org/index_en.php |

## 3. OCR, ML and images

| Component | Licence (SPDX) | Commercial use | How we use it | Status | Source |
|---|---|---|---|---|---|
| PaddleOCR | Apache-2.0 | yes | Source of the PP-OCRv5 models (listed below); the PaddleOCR library itself is not installed | Rejected: library not installed, only its PP-OCRv5 models are used through RapidOCR (D102) | https://github.com/PaddlePaddle/PaddleOCR/blob/main/LICENSE |
| PaddlePaddle | Apache-2.0 | yes | Runtime for PaddleOCR | Rejected: inference failed on this machine's CPU in Phase 6, even with libgomp1, libgl1 and libglib2.0-0 added (D102) | https://github.com/PaddlePaddle/Paddle/blob/develop/LICENSE |
| PP-OCRv5 model weights (PP-OCRv5_mobile_det, en_PP-OCRv5_mobile_rec, PP-OCRv5_server_det, PP-OCRv5_server_rec) | Apache-2.0 | yes | OCR models, run as ONNX through RapidOCR (Phase 6). Checked 24 Oct 2026 on PaddlePaddle's official Hugging Face model cards (licence field: apache-2.0 for all four). Only the two mobile models ship in the worker image; the server models were benchmarked and left out (D103) | Chosen | https://huggingface.co/PaddlePaddle/en_PP-OCRv5_mobile_rec |
| PP-OCRv5 ONNX conversions (RapidAI/RapidOCR on ModelScope, v3.10.0) | Apache-2.0 | yes | The exact files we download, pinned by SHA-256 (`app/legalhash/ocr_models.py`). Repository licence on ModelScope: Apache License 2.0. Note: RapidOCR's `MODEL_LICENSES.md` lists only its default PP-OCRv6 and v2 classifier files, not these v5 conversions, so their licence rests on the repository licence plus the upstream model cards (see Open items) | Chosen | https://www.modelscope.cn/models/RapidAI/RapidOCR |
| RapidOCR 3.10.0 | Apache-2.0 | yes | Runs the PP-OCRv5 ONNX models (D102). Worker image only | Chosen | https://github.com/RapidAI/RapidOCR/blob/main/LICENSE |
| ONNX Runtime 1.31.0 | MIT | yes | Inference runtime for RapidOCR. It tries to set up telemetry at start-up; we call `disable_telemetry_events()`, the worker has no internet route, and the read-only file system stops it saving a device ID | Chosen | https://github.com/microsoft/onnxruntime/blob/main/LICENSE |
| Tesseract 5.5.0 (Debian package tesseract-ocr 5.5.0-1+b1) | Apache-2.0 (some files MIT) | yes | OCR engine candidate and page-orientation detection (OSD). Checked in the Debian copyright file in the worker image | Chosen | https://github.com/tesseract-ocr/tesseract/blob/main/LICENSE |
| Tesseract trained data: eng and osd (Debian tesseract-ocr-eng and tesseract-ocr-osd 1:4.1.0-2, upstream tessdata_fast) | Apache-2.0 | yes | English recognition and orientation data. Checked in the Debian copyright files in the worker image | Chosen | https://github.com/tesseract-ocr/tessdata_fast/blob/main/LICENSE |
| PyTorch | BSD-3-Clause (wheel bundles other permissive licences, including BSL-1.0 = Boost) | yes | Model training and inference | Chosen | https://raw.githubusercontent.com/pytorch/pytorch/main/LICENSE |
| Hugging Face Transformers | Apache-2.0 | yes | Model loading | Chosen | https://github.com/huggingface/transformers/blob/main/LICENSE |
| google/muril-base-cased | Apache-2.0 | yes | Narrative encoder candidate | Chosen (candidate) | https://huggingface.co/api/models/google/muril-base-cased |
| intfloat/e5-base-v2 | MIT | yes | English encoder candidate | Chosen (candidate) | https://huggingface.co/api/models/intfloat/e5-base-v2 |
| google-bert/bert-base-uncased | Apache-2.0 | yes | English encoder candidate | Chosen (candidate) | https://huggingface.co/api/models/google-bert/bert-base-uncased |
| sentence-transformers/all-MiniLM-L6-v2 | Apache-2.0 | yes | English encoder candidate, plain embedding baseline | Chosen (candidate) | https://huggingface.co/api/models/sentence-transformers/all-MiniLM-L6-v2 |
| sentence-transformers/LaBSE | Apache-2.0 | yes | Embedding baseline | Evaluation only | https://huggingface.co/api/models/sentence-transformers/LaBSE |
| intfloat/multilingual-e5-base | MIT | yes | Embedding baseline | Evaluation only | https://huggingface.co/api/models/intfloat/multilingual-e5-base |
| ai4bharat/indic-bert, IndicBERT v2 | MIT | yes | Not needed while English only (D39) | Alternative | https://huggingface.co/api/models/ai4bharat/indic-bert |
| Surya OCR code | Apache-2.0 | yes | n/a | Rejected: the code licence is fine, but it is only useful with the restricted weights below (D59) | https://github.com/datalab-to/surya/blob/master/LICENSE |
| Surya OCR weights | Modified AI Pubs OpenRAIL-M (older weights CC BY-NC-SA-4.0) | restricted | n/a | Rejected: free only for research, personal use and startups under a revenue limit (D59) | https://raw.githubusercontent.com/datalab-to/surya/master/README.md |
| opencv-python | Apache-2.0 (package); MIT (wrapper repo) | yes | Image processing | Chosen | https://github.com/opencv/opencv-python/blob/4.x/LICENSE.txt |
| imagehash | BSD-2-Clause | yes | Perceptual hashes | Chosen | https://github.com/JohannesBuchner/imagehash/blob/master/LICENSE |
| NumPy | BSD-3-Clause | yes | Arrays | Chosen | https://raw.githubusercontent.com/numpy/numpy/main/LICENSE.txt |
| Pillow | MIT-CMU | yes | Images | Chosen | https://raw.githubusercontent.com/python-pillow/Pillow/main/LICENSE |

### OCR transitive dependencies (worker image, Phase 6)

Read from the installed package metadata in the worker image on 24 October 2026. None is non-commercial.

| Component | Licence (SPDX) | Commercial use | How we use it | Status | Source |
|---|---|---|---|---|---|
| pyclipper 1.4.0 | MIT | yes | Dependency of rapidocr (worker image) | Chosen | https://pypi.org/project/pyclipper/ |
| shapely 2.2.0 | BSD-3-Clause | yes | Dependency of rapidocr (worker image) | Chosen | https://pypi.org/project/shapely/ |
| omegaconf 2.4.0 | BSD-3-Clause | yes | Dependency of rapidocr (worker image) | Chosen | https://pypi.org/project/omegaconf/ |
| PyYAML 6.0.3 | MIT | yes | Dependency of rapidocr (worker image) | Chosen | https://pypi.org/project/PyYAML/ |
| colorlog 6.12.0 | MIT | yes | Dependency of rapidocr (worker image) | Chosen | https://pypi.org/project/colorlog/ |
| tqdm 4.70.1 | MPL-2.0 AND MIT | yes | Dependency of rapidocr; MPL-2.0 is file-level copyleft, used unmodified (worker image) | Chosen | https://pypi.org/project/tqdm/ |
| six 1.17.0 | MIT | yes | Dependency of rapidocr (worker image) | Chosen | https://pypi.org/project/six/ |
| requests 2.34.2 | Apache-2.0 | yes | Dependency of rapidocr (worker image) | Chosen | https://pypi.org/project/requests/ |
| urllib3 2.8.0 | MIT | yes | Dependency of requests (worker image) | Chosen | https://pypi.org/project/urllib3/ |
| idna 3.20 | BSD-3-Clause | yes | Dependency of requests (worker image) | Chosen | https://pypi.org/project/idna/ |
| charset-normalizer 3.5.2 | MIT | yes | Dependency of requests (worker image) | Chosen | https://pypi.org/project/charset-normalizer/ |
| certifi 2026.10.23 | MPL-2.0 | yes | Dependency of requests; file-level copyleft, used unmodified (worker image) | Chosen | https://pypi.org/project/certifi/ |
| flatbuffers 25.12.19 | Apache-2.0 | yes | Dependency of onnxruntime (worker image) | Chosen | https://pypi.org/project/flatbuffers/ |
| protobuf 7.36.2 | BSD-3-Clause | yes | Dependency of onnxruntime (worker image) | Chosen | https://pypi.org/project/protobuf/ |
| packaging 26.3 | Apache-2.0 OR BSD-2-Clause | yes | Dependency of onnxruntime (worker image) | Chosen | https://pypi.org/project/packaging/ |

## 4. Documents, PDF and QR

| Component | Licence (SPDX) | Commercial use | How we use it | Status | Source |
|---|---|---|---|---|---|
| ReportLab (open source) 5.0.1 | BSD (PyPI only) | yes | PDF drawing (dataset generator; since Phase 26 the forensic report and the Section 63 draft, D198; in `requirements.txt` for the API image) | Chosen | https://pypi.org/pypi/reportlab/json |
| WeasyPrint | BSD-3-Clause | yes | HTML to PDF reports | Alternative, not used: needs Pango system libraries in the API image; reports are drawn with ReportLab instead (D198) | https://github.com/Kozea/WeasyPrint/blob/main/LICENSE |
| pypdfium2 | BSD-3-Clause OR Apache-2.0 (PyPI only) | yes | PDF rendering and text extraction | Chosen | https://pypi.org/pypi/pypdfium2/json |
| PDFium | BSD-3-Clause | yes | Bundled in pypdfium2 | Chosen | https://pdfium.googlesource.com/pdfium/+/refs/heads/main/LICENSE |
| segno 1.6.6 | BSD-3-Clause | yes | QR generation (D61); in `requirements.txt` from Phase 16 for the authenticator setup QR code; also writes the QR of a QR-sealed copy (Phase 23, D187) | Chosen | https://github.com/heuer/segno/blob/master/LICENSE |
| pyzbar | MIT | yes | QR reading (D61) | Rejected: not used since D187, the QR is read with OpenCV, which is already in the worker image | https://github.com/NaturalHistoryMuseum/pyzbar/blob/master/LICENSE.txt |
| ZBar | LGPL-2.1 | yes (copyleft conditions) | Shared library loaded unmodified by pyzbar | Rejected: not used since D187, there is no pyzbar so no ZBar | https://github.com/mchehab/zbar/blob/master/LICENSE.md |
| python-qrcode | BSD-3-Clause (PyPI also shows an "Other/Proprietary" classifier) | yes, minor doubt | n/a | Alternative: segno avoids the doubt | https://raw.githubusercontent.com/lincolnloop/python-qrcode/main/LICENSE |
| PyMuPDF | AGPL-3.0 or Artifex commercial | yes (copyleft conditions) | n/a | Rejected: AGPL for an in-process library; pypdfium2 does the same job | https://github.com/pymupdf/PyMuPDF/blob/main/COPYING |

## 5. Frontend

| Component | Licence (SPDX) | Commercial use | How we use it | Status | Source |
|---|---|---|---|---|---|
| React | MIT | yes | UI | Chosen | https://github.com/react/react/blob/main/LICENSE |
| TypeScript | Apache-2.0 | yes | UI language | Chosen | https://github.com/microsoft/TypeScript/blob/main/LICENSE.txt |
| Vite | MIT | yes | Build tool | Chosen | https://github.com/vitejs/vite/blob/main/LICENSE |
| Tailwind CSS | MIT | yes | Styling | Chosen | https://github.com/tailwindlabs/tailwindcss/blob/main/LICENSE |
| Node.js | MIT (bundles third-party licences) | yes | Builds the frontend (24 LTS, D69) | Chosen | https://github.com/nodejs/node/blob/main/LICENSE |
| Vitest | MIT | yes | Frontend tests | Dev/test only | https://www.npmjs.com/package/vitest |
| jsdom | MIT | yes | Browser environment for frontend tests | Dev/test only | https://www.npmjs.com/package/jsdom |
| @testing-library/react | MIT | yes | Frontend tests | Dev/test only | https://www.npmjs.com/package/@testing-library/react |
| @vitejs/plugin-react | MIT | yes | Vite plugin for React | Dev/test only | https://www.npmjs.com/package/@vitejs/plugin-react |
| @types/react, @types/react-dom | MIT | yes | TypeScript types | Dev/test only | https://www.npmjs.com/package/@types/react |
| React Router (react-router-dom) | MIT | yes | Page routing | Chosen | https://www.npmjs.com/package/react-router-dom |
| Zustand | MIT | yes | Session and demo-data state | Chosen | https://www.npmjs.com/package/zustand |
| React Hook Form | MIT | yes | Forms | Chosen | https://www.npmjs.com/package/react-hook-form |
| @hookform/resolvers | MIT | yes | Connects forms to Zod checks | Chosen | https://www.npmjs.com/package/@hookform/resolvers |
| Zod | MIT | yes | Form validation | Chosen | https://www.npmjs.com/package/zod |
| Lucide (lucide-react) | ISC | yes | Icons | Chosen | https://www.npmjs.com/package/lucide-react |
| qrcode | MIT | yes | QR images in the demo screens | Chosen | https://www.npmjs.com/package/qrcode |
| Inter (@fontsource-variable/inter) | OFL-1.1 | yes | UI font, bundled with the app (no font host contacted) | Chosen | https://www.npmjs.com/package/@fontsource-variable/inter |
| JetBrains Mono (@fontsource/jetbrains-mono) | OFL-1.1 | yes | Font for hashes and IDs, bundled with the app | Chosen | https://www.npmjs.com/package/@fontsource/jetbrains-mono |
| @tailwindcss/vite | MIT | yes | Tailwind build step | Dev/test only | https://www.npmjs.com/package/@tailwindcss/vite |
| @testing-library/jest-dom, @testing-library/user-event | MIT | yes | Frontend tests | Dev/test only | https://www.npmjs.com/package/@testing-library/jest-dom |
| ESLint 8, typescript-eslint, eslint-plugin-react, eslint-plugin-react-hooks, eslint-plugin-jsx-a11y | MIT | yes | Frontend lint (accessibility rules included) | Dev/test only | https://www.npmjs.com/package/eslint |
| Prettier | MIT | yes | Code formatting | Dev/test only | https://www.npmjs.com/package/prettier |
| @types/node, @types/qrcode | MIT | yes | TypeScript types | Dev/test only | https://www.npmjs.com/package/@types/node |

## 6. Baselines (research only)

| Component | Licence (SPDX) | Commercial use | How we use it | Status | Source |
|---|---|---|---|---|---|
| ssdeep (C library) | GPL-2.0-or-later | yes (copyleft conditions) | ssdeep baseline runs only, never shipped (D61) | Evaluation only | https://raw.githubusercontent.com/ssdeep-project/ssdeep/master/COPYING |
| python ssdeep bindings | LGPL-3.0-or-later (links GPL libfuzzy) | yes (copyleft conditions) | Same as above | Evaluation only | https://github.com/DinoTools/python-ssdeep/blob/master/LICENSE |
| ppdeep | Apache-2.0 (PyPI only) | yes | Pure-Python ssdeep, preferred where results match | Evaluation only | https://pypi.org/pypi/ppdeep/json |
| TLSH / py-tlsh | Apache-2.0 OR BSD | yes | TLSH baseline | Evaluation only | https://raw.githubusercontent.com/trendmicro/tlsh/master/LICENSE |

### Baseline environments (Phase 11, D122)

Versions as pinned in `ml/requirements-eval.txt` (host, `.venv-eval`), `ml/requirements-eval-tlsh.txt` (eval container) and `requirements-dev.txt`. Licences read from the installed package metadata or the PyPI JSON API on 10 November 2026. None of these ship in the app images.

| Component | Licence (SPDX) | Commercial use | How we use it | Status | Source |
|---|---|---|---|---|---|
| ppdeep 20260221 | Apache-2.0 | yes | Second ssdeep implementation, shown beside the reference one (D124); also in `requirements-dev.txt` so its tests run in CI | Evaluation only | https://pypi.org/pypi/ppdeep/json |
| py-tlsh 5.0.0 | Apache-2.0 OR BSD (PyPI: "Apache or BSD") | yes | TLSH baseline, built from source in the eval container (no wheels exist) | Evaluation only | https://pypi.org/pypi/py-tlsh/json |
| python-ssdeep 3.4 | LGPL-3.0-or-later | yes (copyleft conditions) | Eval container only: the reported ssdeep baseline (D124); never shipped (D61) | Evaluation only | https://pypi.org/pypi/ssdeep/json |
| libfuzzy (Debian packages libfuzzy-dev, libfuzzy2) | GPL-2.0-or-later | yes (copyleft conditions) | The ssdeep C library under python-ssdeep, eval container only, unmodified | Evaluation only | https://raw.githubusercontent.com/ssdeep-project/ssdeep/master/COPYING |
| cffi 2.1.1 | MIT-0 | yes | Needed by python-ssdeep, eval container only | Evaluation only | https://pypi.org/pypi/cffi/json |
| pycparser 3.12 | BSD-3-Clause | yes | Needed by cffi, eval container only | Evaluation only | https://pypi.org/pypi/pycparser/json |
| six 1.17.0 | MIT | yes | Needed by python-ssdeep, eval container only | Evaluation only | https://pypi.org/pypi/six/json |
| setuptools 80.10.2, wheel 0.48.0 | MIT | yes | Build stage of the eval image only (python-ssdeep needs `pkg_resources`, D124); not in the run stage | Evaluation only | https://pypi.org/pypi/setuptools/json |
| ImageHash 4.3.2 | BSD-2-Clause | yes | pHash baseline (whole page); also in `requirements-dev.txt` | Evaluation only (Phase 14 may use it for region hashes) | https://github.com/JohannesBuchner/imagehash/blob/master/LICENSE |
| SciPy 1.18.1 | BSD-3-Clause (PyPI classifier: BSD License) | yes | Needed by ImageHash (DCT) | Evaluation only | https://pypi.org/pypi/scipy/json |
| PyWavelets 1.10.0 | MIT AND BSD-3-Clause | yes | Needed by ImageHash | Evaluation only | https://pypi.org/pypi/PyWavelets/json |
| PyTorch 2.15.0 (CPU wheel) | Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND ISC AND MIT AND Zlib (wheel metadata) | yes | Runs MuRIL for the embedding baseline | Evaluation only (Phase 12 trains with it) | https://pypi.org/pypi/torch/json |
| Transformers 5.22.2 | Apache-2.0 | yes | Loads MuRIL and its tokenizer | Evaluation only | https://pypi.org/pypi/transformers/json |
| google/muril-base-cased, revision afd9f36c7923d54e97903922ff1b260d091d202f | Apache-2.0 | yes | Plain embedding cosine baseline (mean-pooled, no training). Files pinned by SHA-256 in `ml/eval/baselines/embed.py`; `pytorch_model.bin` matches the LFS SHA-256 the Hugging Face API lists | Evaluation only | https://huggingface.co/api/models/google/muril-base-cased |
| tokenizers 0.23.3, safetensors 0.8.0, huggingface_hub 2.4.0, hf-xet 1.8.0 | Apache-2.0 | yes | Needed by Transformers (tokenizer, model download) | Evaluation only | https://pypi.org/pypi/tokenizers/json |
| regex 2026.11.9 | Apache-2.0 AND CNRI-Python | yes | Needed by Transformers | Evaluation only | https://pypi.org/pypi/regex/json |
| sympy 1.14.0, mpmath 1.3.0 | BSD (PyPI classifier: BSD License) | yes | Needed by PyTorch | Evaluation only | https://pypi.org/pypi/sympy/json |
| networkx 3.7, Jinja2 3.1.6, MarkupSafe 3.0.4, fsspec 2026.9.0, httpx2 2.16.0, httpcore2 2.16.0 | BSD-3-Clause (Jinja2: PyPI classifier BSD License) | yes | Needed by PyTorch or huggingface_hub | Evaluation only | https://pypi.org/pypi/networkx/json |
| filelock 4.2.10, typer 0.29.0, truststore 0.10.5, setuptools 84.2.1 | MIT | yes | Needed by PyTorch or huggingface_hub | Evaluation only | https://pypi.org/pypi/filelock/json |
| shellingham 1.5.4 | ISC | yes | Needed by typer | Evaluation only | https://pypi.org/pypi/shellingham/json |
| onnx 1.23.2, onnx-ir 1.1.0, ml_dtypes 0.6.0 | Apache-2.0 | yes | ONNX export of the narrative hash (Phase 12, `.venv-eval` only) | Evaluation only | https://pypi.org/pypi/onnx/json |
| onnxscript 0.7.2 | MIT | yes | Needed by the PyTorch ONNX exporter (`.venv-eval` only) | Evaluation only | https://pypi.org/pypi/onnxscript/json |
| Narrative hash v1 (our model: fine-tuned `google/muril-base-cased`) | Apache-2.0 (the MuRIL licence; the fine-tuned weights are a derivative work of MuRIL) | yes | The N part of the Legal Hash, run in the worker as ONNX (D125, D126). Weights not in git; SHA-256 in `docs/MODEL_CARD.md` | Chosen | https://huggingface.co/api/models/google/muril-base-cased |
| Field tagger v1 (our model: fine-tuned `google/muril-base-cased`) | Apache-2.0 (the MuRIL licence; the fine-tuned weights are a derivative work of MuRIL) | yes | Fills fields the rules miss and flags disagreements (D128); optional in the worker (D129). Weights not in git; SHA-256 in `docs/MODEL_CARD.md` | Chosen | https://huggingface.co/api/models/google/muril-base-cased |

## 7. Development, CI and security tools

| Component | Licence (SPDX) | Commercial use | How we use it | Status | Source |
|---|---|---|---|---|---|
| pytest | MIT | yes | Tests | Dev/test only | https://github.com/pytest-dev/pytest/blob/main/LICENSE |
| PyYAML | MIT | yes | Reads docker-compose.yml and the workflow in tests | Dev/test only | https://pypi.org/pypi/PyYAML/json |
| Bandit | Apache-2.0 | yes | Python SAST in CI | Dev/test only | https://github.com/PyCQA/bandit/blob/main/LICENSE |
| Semgrep CE engine | LGPL-2.1-or-later | yes (copyleft conditions) | SAST in CI, not shipped | Dev/test only | https://github.com/semgrep/semgrep/blob/develop/LICENSE |
| Semgrep Registry rules | Semgrep Rules License v1.0 | yes (internal business use only, no redistribution) | Run in CI only; never copied into the repo, because the licence forbids redistribution | Dev/test only | https://semgrep.dev/legal/rules-license/ |
| pip-audit | Apache-2.0 | yes | Dependency audit in CI | Dev/test only | https://github.com/pypa/pip-audit/blob/main/LICENSE |
| gitleaks | MIT | yes | Secret scanning in CI | Dev/test only | https://github.com/gitleaks/gitleaks/blob/master/LICENSE |
| OWASP ZAP | Apache-2.0 | yes | DAST scan (Phase 27) | Dev/test only | https://github.com/zaproxy/zaproxy/blob/main/LICENSE |

## 8. Container base images

| Image | Licence of the main software | Status | Source |
|---|---|---|---|
| python:3.12.15-slim-trixie | PSF-2.0 (Python), Debian packages under their own free licences | Chosen | https://hub.docker.com/_/python |
| node:24.22.0-alpine3.24 (build stage only) | MIT (Node.js) | Chosen | https://hub.docker.com/_/node |
| nginxinc/nginx-unprivileged:1.30.6-alpine3.24 | BSD-2-Clause (nginx) | Chosen | https://hub.docker.com/r/nginxinc/nginx-unprivileged |
| postgres:17.11-alpine3.24 | PostgreSQL | Chosen | https://hub.docker.com/_/postgres |
| valkey/valkey:8.1.10-alpine3.24 | BSD-3-Clause | Chosen | https://hub.docker.com/r/valkey/valkey |
| chrislusf/seaweedfs:4.48 | Apache-2.0 | Chosen | https://hub.docker.com/r/chrislusf/seaweedfs |
| openbao/openbao:2.7.1 | MPL-2.0 | Chosen | https://hub.docker.com/r/openbao/openbao |
| clamav/clamav:1.4.6 | GPL-2.0 (separate container, unmodified) | Chosen | https://hub.docker.com/r/clamav/clamav |

## 9. Data and documents we reuse

| Item | Licence or terms | How we use it | Status | Source |
|---|---|---|---|---|
| OWASP ASVS 5.0.0 (CSV of requirements) | CC BY-SA 4.0 | Copied into `docs/asvs/` to generate `ASVS_CHECKLIST.md`, with attribution | Chosen | https://raw.githubusercontent.com/OWASP/ASVS/v5.0.0_release/LICENSE.md |
| Meghalaya Police Circular No. 03/2024 (FIR format) | Government publication; reuse terms not stated (TODO: verify before redistributing the PDF) | Field order for our own FIR layout; the PDF is kept for reference only | Chosen (reference only) | https://megpolice.gov.in/sites/default/files/circular-no.3-2024-first-information-report.pdf |

## Open items

- PP-OCRv5 ONNX files (Phase 6): the upstream weights are Apache-2.0 (official model cards) and the ModelScope repository we download from is Apache-2.0, but RapidOCR's per-file `MODEL_LICENSES.md` does not list these v5 conversions. **Needs a human decision:** accept on the repository licence plus the upstream model cards (recommended), or ask the RapidOCR maintainers to list them. If the worker image is ever given to others, Apache-2.0 section 4 applies: ship the licence text and keep attribution to PaddleOCR and RapidOCR.
- ReportLab and ppdeep were confirmed from PyPI metadata only. Open their LICENSE files when they are installed.
- pypdfium2 5.14.0 (installed in Phase 5): the wheel ships Apache-2.0, BSD-3-Clause and CC-BY-4.0 licence texts, plus build licences for the bundled libraries (PDFium, FreeType, ICU, Little CMS, libjpeg-turbo, OpenJPEG, libpng, zlib, Abseil and others). CC BY 4.0 allows commercial use with attribution. Which files the CC-BY-4.0 text covers is not stated in the package metadata (TODO: verify in the pypdfium2 repository).
- boto3, botocore, s3transfer, jmespath, python-dateutil, six, urllib3 and python-multipart (Phase 5) were confirmed from installed package metadata only.
- Docker Desktop has its own terms. If anyone uses Docker Desktop instead of Docker Engine, check them (TODO: verify).
