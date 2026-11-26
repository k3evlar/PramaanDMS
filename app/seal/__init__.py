"""Ed25519 intake seals and RFC 3161 time-stamps (Phase 19).

- `record.py`   the canonical intake record that is signed
- `models.py`   `seals` and `seal_timestamps` (append-only)
- `service.py`  signing at intake, time-stamping in the worker, live checks for the API
- `verify.py`   pure check functions (signature, time-stamp token); no database, no network
- `tsa.py`      RFC 3161 request and reply handling
- `api.py`      the two endpoints
"""
