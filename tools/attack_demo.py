"""Phase 27 attack demo on the running stack. Five attacks, each one must be caught and shown.

    python tools/attack_demo.py [--base https://127.0.0.1:8443] [--only a,b,c,d,e]

Needs the stack up (`docker compose up -d --wait`), the demo accounts (data/demo_accounts.txt), the dataset folder
`dataset_v3/base_docs` and Docker (for `docker compose exec`). It makes a NEW demo case and attacks only the rows and objects
that case made. It deletes nothing that exists; the two rows it edits by hand are put back at the end of their attack.

  a  Direct database edit of a custody row           -> the transparency log checker reports `row_edited`
  b  Stored file: lock, overwrite and a changed pointer
                                                     -> storage refuses the delete; the live check reports the change
  c  An Admin opens evidence                         -> 403 and an `access.denied` custody event
  d  A swapped model file and an edited threshold    -> the signed registry refuses both (a temporary copy is used;
                                                        data/models is only read)
  e  A forged QR code                                -> the public page answers "This QR code is not valid."

The database is edited as the database owner role (what an insider with database access would use). The app's own role
cannot edit these tables (docs/THREAT_MODEL.md). Exit code 0 when every attack was caught.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so `python tools/attack_demo.py` finds `tools` and `app`

from tools import demo_lib as lib  # noqa: E402
from tools.demo_qr_copy import photos, public_check  # noqa: E402

ROOT = lib.ROOT
ADMIN = "USR-ADM-0001"
RESULTS: dict[str, dict[str, Any]] = {}


def psql(sql: str) -> str:
    """One SQL statement as the database owner role, inside the postgres container. Returns the plain output."""
    p = subprocess.run(["docker", "compose", "exec", "-T", "postgres", "psql", "-U", "pramaan_admin", "-d", "pramaan",
                        "-At", "-v", "ON_ERROR_STOP=1", "-c", sql], cwd=ROOT, capture_output=True, text=True, timeout=120)
    if p.returncode != 0:
        raise SystemExit(f"psql failed: {p.stderr.strip()[:300]}")
    return p.stdout.strip()


def in_api(code: str) -> dict[str, Any]:
    """Run a short Python program inside the api container (it has the app's storage credentials). It must print one
    JSON line."""
    p = subprocess.run(["docker", "compose", "exec", "-T", "api", "python", "-"], cwd=ROOT, input=code, capture_output=True,
                       text=True, timeout=180)
    lines = [ln for ln in p.stdout.splitlines() if ln.startswith("{")]
    if p.returncode != 0 or not lines:
        raise SystemExit(f"api container run failed: {p.stderr.strip()[-400:]}")
    return json.loads(lines[-1])


def say(text: str = "") -> None:
    print(text, flush=True)


def verdict(key: str, caught: bool, shown: str) -> None:
    RESULTS[key] = {"caught": caught, "shown": shown}
    say(f"   RESULT {key.upper()}: {'CAUGHT' if caught else 'NOT CAUGHT'}. {shown}")


def custody_event_id(doc_id: str, event_type: str) -> int:
    return int(psql(f"select id from pramaan.custody_events where document_id = '{doc_id}' and event_type = '{event_type}' "  # nosec B608 - ids come from rows this script made, not from user input
                    "order by id limit 1"))


def wait_for_leaf(event_id: int) -> None:
    for _ in range(40):  # the sequencer turns events into log leaves every 10 seconds
        if psql(f"select count(*) from pramaan.ledger_leaves where custody_event_id = {event_id}") == "1":  # nosec B608 - ids come from rows this script made, not from user input
            return
        time.sleep(5)
    raise SystemExit("the event did not reach the transparency log in 200 seconds")


def attack_a(aud: Any, doc_id: str) -> None:
    say("\nA. Direct database edit of a custody row")
    ev = custody_event_id(doc_id, "document.uploaded")
    wait_for_leaf(ev)
    before = lib.post(aud, "/api/ledger/check")
    say(f"   1. before the edit: the checker ran over {before['leaves_checked']} leaves; problems about event {ev}: "
        f"{[p for p in before['problems'] if ev in json.dumps(p['details'])]}")
    original = psql(f"select actor_id from pramaan.custody_events where id = {ev}")  # nosec B608 - ids come from rows this script made, not from user input
    psql(f"update pramaan.custody_events set actor_id = 'USR-FORGED-0000' where id = {ev}")  # nosec B608 - ids come from rows this script made, not from user input
    say(f"   2. as the database owner, the actor of event {ev} (a demo upload) was changed from {original} to USR-FORGED-0000")
    try:
        after = lib.post(aud, "/api/ledger/check")
    finally:
        psql(f"update pramaan.custody_events set actor_id = '{original}' where id = {ev}")  # nosec B608 - ids come from rows this script made, not from user input
    hits = [p for p in after["problems"] if p["kind"] == "row_edited" and str(ev) in json.dumps(p["details"], default=str)]
    say(f"   3. the Auditor ran the checker: ok={after['ok']}, new alerts={after['new_alerts']}; for event {ev}: "
        f"{[(p['kind'], p['details']) for p in hits]}")
    say(f"   4. the row was put back. The alert stays in the append-only alerts table: alerts total now {after['alerts_total']}.")
    verdict("a", bool(hits) and not after["ok"], "the checker reported row_edited for the changed custody row")


S3_ATTACK = r'''
import hashlib, json, os
from app.config import load_settings
from app.evidence.storage import S3ObjectStore
s = load_settings()
st = S3ObjectStore.from_settings(s)
c, b, key, vid = st._s3, st.bucket, "__KEY__", "__VID__"
out = {}
def code(e):
    return getattr(e, "response", {}).get("Error", {}).get("Code", type(e).__name__)
try:
    c.delete_object(Bucket=b, Key=key, VersionId=vid); out["delete_locked_version"] = "ALLOWED"
except Exception as e:
    out["delete_locked_version"] = code(e)
try:
    c.put_object_retention(Bucket=b, Key=key, VersionId=vid, Retention={"Mode": "COMPLIANCE", "RetainUntilDate": "2020-01-01T00:00:00Z"})
    out["shorten_retention"] = "ALLOWED"
except Exception as e:
    out["shorten_retention"] = code(e)
try:
    r = c.put_object(Bucket=b, Key=key, Body=b"attacker bytes, not the evidence")
    out["overwrite_same_key"] = "new version " + r["VersionId"]; out["new_version"] = r["VersionId"]
except Exception as e:
    out["overwrite_same_key"] = "REFUSED " + code(e)
cur = c.get_object(Bucket=b, Key=key)
out["latest_version_is_attackers"] = cur["Body"].read(40).startswith(b"attacker")
orig = c.get_object(Bucket=b, Key=key, VersionId=vid)["Body"].read()
out["recorded_version_still_reads"] = len(orig) > 0
print(json.dumps(out))
'''

S3_CLEAN = r'''
import json
import re
from app.config import load_settings
from app.evidence.storage import S3ObjectStore
st = S3ObjectStore.from_settings(load_settings())
try:
    st._s3.delete_object(Bucket=st.bucket, Key="__KEY__", VersionId="__NEW__"); print(json.dumps({"deleted_attackers_version": True}))
except Exception as e:
    print(json.dumps({"deleted_attackers_version": False, "why": getattr(e, "response", {}).get("Error", {}).get("Code", "")}))
'''


def attack_b(sho: Any, doc_id: str) -> None:
    say("\nB. Stored file: lock, overwrite and a changed pointer")
    row = psql("select so.id, so.object_key, so.version_id, so.lock_mode from pramaan.storage_objects so join "  # nosec B608 - ids come from rows this script made, not from user input
               f"pramaan.document_versions v on v.storage_object_id = so.id where v.document_id = '{doc_id}'")
    so_id, key, vid, lock = row.split("|")
    say(f"   1. the stored original of the demo document: key {key}, storage version {vid}, lock {lock}")
    ok = lib.post(sho, f"/api/documents/{doc_id}/versions/1/qr-copies", json={"reason": "Attack demo: before the attack"})
    say(f"   2. before the attack the live check passes: the Supervisor could issue QR copy {ok['copy_id']}")
    res = in_api(S3_ATTACK.replace("__KEY__", key).replace("__VID__", vid))
    say(f"   3. with the app's storage credentials: delete of the locked version -> {res['delete_locked_version']}; "
        f"shorten the retention -> {res['shorten_retention']}; write new bytes under the same key -> {res['overwrite_same_key']}")
    say(f"      newest version holds the attacker's bytes: {res['latest_version_is_attackers']}; the recorded version still "
        f"reads: {res['recorded_version_still_reads']}")
    refused_lock = res["delete_locked_version"] != "ALLOWED" and res["shorten_retention"] != "ALLOWED"
    new = res.get("new_version")
    caught_pointer = False
    if new:
        psql(f"update pramaan.storage_objects set version_id = '{new}' where id = '{so_id}'")  # nosec B608 - ids come from rows this script made, not from user input
        say(f"   4. as the database owner, the pointer was changed to the attacker's version {new}")
        try:
            r = sho.post(f"/api/documents/{doc_id}/versions/1/qr-copies", json={"reason": "Attack demo: after the pointer change"})
        finally:
            psql(f"update pramaan.storage_objects set version_id = '{vid}' where id = '{so_id}'")  # nosec B608 - ids come from rows this script made, not from user input
        say(f"   5. the live check ran when the Supervisor asked for a copy: HTTP {r.status_code} {r.json().get('error')}: "
            f"{r.json().get('message')}")
        caught_pointer = r.status_code == 409 and r.json().get("error") == "original_check_failed"
        refused = in_api(S3_CLEAN.replace("__KEY__", key).replace("__NEW__", new))
        say(f"   6. pointer put back; the attacker's version removed from storage: {refused['deleted_attackers_version']}. "
            "The recorded version was never changed.")
        again = lib.post(sho, f"/api/documents/{doc_id}/versions/1/qr-copies", json={"reason": "Attack demo: after the restore"})
        say(f"   7. after the restore the check passes again (copy {again['copy_id']})")
    else:
        say("   4. storage refused the overwrite itself, so there is no changed object to point at")
        caught_pointer = True
    verdict("b", refused_lock and caught_pointer,
            f"Object Lock refused the delete ({res['delete_locked_version']}) and the retention change "
            f"({res['shorten_retention']}); a changed pointer was refused by the live check (409 original_check_failed)")


def attack_c(aud: Any, doc_id: str) -> None:
    say("\nC. An Admin opens evidence")
    adm = lib.signed_in(ADMIN)
    codes = {}
    for path in (f"/api/documents/{doc_id}", f"/api/documents/{doc_id}/custody", f"/api/documents/{doc_id}/versions/1/seal"):
        r = adm.get(path)
        codes[path.replace(doc_id, "<doc>")] = r.status_code
    say(f"   1. the Admin asked for the document, its custody timeline and its seal: {codes}")
    time.sleep(2)
    ev = lib.get(aud, "/api/custody/events?event_type=access.denied&limit=500")
    items = ev["events"] if isinstance(ev, dict) and "events" in ev else ev
    mine = [e for e in items if e.get("actor_id") == ADMIN and doc_id in json.dumps(e.get("details", {}))]
    say(f"   2. the Auditor reads the custody log: {len(mine)} `access.denied` events by {ADMIN} name this document; latest "
        f"details: {mine[0]['details'] if mine else None}")
    verdict("c", all(v == 403 for v in codes.values()) and len(mine) >= len(codes),
            "403 for every request and one access.denied event each")


def attack_d() -> None:
    say("\nD. Model swap and a changed threshold")
    from app.legalhash import registry as reg

    real = reg.load()
    models = ROOT / "data" / "models"
    folder = models / real.model("narrative_hash")["folder"]
    t = time.perf_counter()
    real.check_model_files("narrative_hash", folder)
    say(f"   1. the real model folder passes the registry check ({time.perf_counter() - t:.1f} s; the files are only read)")
    tmp = Path(tempfile.mkdtemp(prefix="pramaan_attack_d_"))
    try:
        fake = tmp / "narrative_hash" / "muril_v1"
        fake.mkdir(parents=True)
        for name in real.expected("narrative_hash"):
            if name.endswith(".onnx"):
                (fake / name).write_bytes(b"a different model, same file name")
            else:
                shutil.copy2(folder / name, fake / name)
        try:
            real.check_model_files("narrative_hash", fake)
            swap_caught = False
            say("   2. the swapped model file was accepted")
        except reg.RegistryError as e:
            swap_caught = True
            say(f"   2. a different file under the model's name, in a temporary copy: REFUSED: {e}")
        try:
            from app.legalhash.runtime import load_runtime

            load_runtime.cache_clear()
            load_runtime(str(tmp))
            load_ok = False
        except reg.RegistryError as e:
            load_ok = True
            say(f"   3. the same swap through the loader the worker uses (load_runtime on the temporary copy): REFUSED: {e}")
        cfg = json.loads(reg.REGISTRY_FILE.read_text(encoding="utf-8"))
        cfg["config"]["n"]["t_n"] = 0.9
        (tmp / "registry.json").write_text(json.dumps(cfg), encoding="utf-8")
        shutil.copy2(reg.SIGNATURE_FILE, tmp / "registry.sig")
        try:
            reg.load(tmp / "registry.json", tmp / "registry.sig")
            thr_caught = False
            say("   4. the edited threshold was accepted")
        except reg.RegistryError as e:
            thr_caught = True
            say(f"   4. the narrative threshold raised to 0.9 in a temporary copy of the registry: REFUSED: {e}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    verdict("d", swap_caught and load_ok and thr_caught, "the signed registry refused the swapped model file and the edited threshold; "
            "nothing under data/models was changed")


def attack_e(sho: Any, base: str, doc_id: str) -> None:
    say("\nE. A forged QR code")
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from app.verify import qr

    issued = lib.post(sho, f"/api/documents/{doc_id}/versions/1/qr-copies", json={"reason": "Attack demo: forged QR"})
    pdf = sho.get(f"/api/qr-copies/{issued['copy_id']}/download").content
    payload = qr.parse(qr.read_qr_texts(qr.images_from_upload(pdf, "application/pdf")[0])[0])
    assert payload is not None
    msg = qr.message_for(issued["copy_id"], payload.document_id, 1, "ab" * 32)
    forged = qr.build_payload(issued["copy_id"], payload.document_id, 1, "ab" * 32, 1, Ed25519PrivateKey.generate().sign(msg))
    paper = qr.stamp_pdf(pdf, "application/pdf", forged.text(), issued["copy_id"], "2026-12-03")
    a = public_check(base, photos(paper))
    say(f"   1. a QR code of the right shape, signed with another key, on a page, photographed, sent to the public page "
        f"(no sign-in): outcome {a.get('outcome')}: \"{a.get('message')}\"")
    verdict("e", a.get("message") == "This QR code is not valid.", f"the public page answered: {a.get('message')}")


def smoke(io: Any, base: str, doc_id: str) -> None:
    """One call each on the live stack for two earlier features that had only run in tests: the Phase 25 date checks and
    one Phase 26 report (a Section 63 draft, made and checked on the server). Not an attack."""
    say("\nS. Smoke check of the Phase 25 date checks and a Phase 26 report (not an attack)")
    r = io.get(f"/api/documents/{doc_id}/backdating")
    body = r.json() if r.status_code == 200 else {}
    say(f"   1. GET /api/documents/<doc>/backdating as the IO -> HTTP {r.status_code}; keys {sorted(body)[:6]}; "
        f"flags: {len(body.get('flags', []))}")
    web = lib.plain(base)
    seen = False
    for path in re.findall(r'src="(/assets/[^"]+\.js)"', web.get("/").text):
        js = web.get(path).text
        seen = seen or "Date checks" in js
        for chunk in re.findall(r'assets/([\w.-]+\.js)', js):  # the lazily loaded page files
            seen = seen or "Date checks" in web.get(f"/assets/{chunk}").text
    say(f"   2. the served web app contains the text of the Date checks panel: {seen} (the panel itself was not opened in a browser)")
    rep = io.post(f"/api/documents/{doc_id}/versions/1/section-63-draft")
    rid = rep.json().get("report_id") if rep.status_code in (200, 201) else None
    ver = io.get(f"/api/reports/{rid}/verify").json() if rid else {}
    say(f"   3. POST section-63-draft as the IO -> HTTP {rep.status_code}, report {rid}; GET /reports/<id>/verify -> {ver}")
    RESULTS["s"] = {"caught": r.status_code == 200 and bool(rid) and bool(ver.get("ok", ver.get("verified"))),
                    "shown": "date checks route and a Section 63 draft answered on the live stack"}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default=lib.BASE)
    ap.add_argument("--only", default="a,b,c,d,e,s", help="a to e are the attacks, s is the smoke check")
    a = ap.parse_args(argv)
    only = set(a.only.split(","))
    if only == {"d"}:
        attack_d()
    else:
        io, sho, aud = (lib.signed_in(lib.USERS[r], a.base) for r in ("IO", "SUPERVISOR", "AUDITOR"))
        source = sorted((lib.ROOT / "dataset_v3" / "base_docs").glob("FIR-*.pdf"))[13]
        _, doc_id, _ = lib.make_demo_case(io, "Attack demo case", source.read_bytes(), source.name,
                                          {lib.USERS["SUPERVISOR"]: "SUPERVISOR", lib.USERS["CLERK"]: "CLERK"})
        say(f"New demo case with {source.name}, uploaded by the IO, read and sealed. Document {doc_id}.")
        if "a" in only:
            attack_a(aud, doc_id)
        if "b" in only:
            attack_b(sho, doc_id)
        if "c" in only:
            attack_c(aud, doc_id)
        if "d" in only:
            attack_d()
        if "e" in only:
            attack_e(sho, a.base, doc_id)
        if "s" in only:
            smoke(io, a.base, doc_id)
    say("\nSUMMARY")
    for k, v in sorted(RESULTS.items()):
        say(f"  {k.upper()}: {'caught' if v['caught'] else 'NOT CAUGHT'}")
    return 0 if RESULTS and all(v["caught"] for v in RESULTS.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
