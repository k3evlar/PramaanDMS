"""Check ppdeep against the reference ssdeep library (Phase 11, D61, D122).

D61 prefers ppdeep (pure Python, Apache-2.0) over the GPL ssdeep library "where results match".
This hashes every copy of a set and every original with both, and compares the hashes and the
match scores of each copy against its original. Runs in the eval container, which has both:

    docker compose -f docker/compose.eval.yml run --rm --entrypoint python eval -m ml.eval.baselines.check_ssdeep --set val_sample
"""

from __future__ import annotations

import argparse
import json
import sys
from importlib import metadata

from .data import DATA, load_set
from .methods import read_bytes


def main(argv: list[str] | None = None) -> int:
    import ppdeep
    import ssdeep

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--set", default="val_sample")
    a = ap.parse_args(argv)
    copies, originals = load_set(a.set)
    hashes: dict[str, tuple[str, str]] = {}
    for c in [*originals.values(), *copies]:
        data = read_bytes([DATA / f for f in c.files])
        hashes[c.copy_id] = (str(ppdeep.hash(data)), str(ssdeep.hash(data)))
    same_hash = sum(p == s for p, s in hashes.values())
    same_score = 0
    diff: list[dict[str, object]] = []
    for c in copies:
        o = originals[c.original_id].copy_id
        sp = ppdeep.compare(hashes[o][0], hashes[c.copy_id][0])
        sc = ssdeep.compare(hashes[o][1], hashes[c.copy_id][1])
        same_score += sp == sc
        if sp != sc and len(diff) < 5:
            diff.append({"copy": c.copy_id, "ppdeep": sp, "ssdeep": sc})
    out = {"set": a.set, "files_hashed": len(hashes), "same_hash": same_hash, "pairs": len(copies),
           "same_score": same_score, "examples_that_differ": diff,
           "ppdeep": metadata.version("ppdeep"), "python_ssdeep": metadata.version("ssdeep")}
    print(json.dumps(out, indent=1))
    return 0 if same_hash == len(hashes) and same_score == len(copies) else 1


if __name__ == "__main__":
    sys.exit(main())
