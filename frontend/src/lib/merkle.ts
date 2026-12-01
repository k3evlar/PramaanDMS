/**
 * Inclusion proof check of the transparency log, in the browser (RFC 9162 section 2.1.3.2, the same
 * rule as app/ledger/merkle.py and tools/verify_ledger.py).
 *
 *   leaf hash = SHA-256(0x00 + leaf data bytes), node hash = SHA-256(0x01 + left + right)
 *
 * The check proves that the leaf is in the tree with the given root. That the root is the one the
 * log signed is a second check (the tree head signature), done by tools/verify_ledger.py.
 */
const HASH_LEN = 32;

const toBytes = (hex: string): Uint8Array | null => {
  if (!/^[0-9a-f]{64}$/.test(hex)) return null;
  const out = new Uint8Array(HASH_LEN);
  for (let i = 0; i < HASH_LEN; i++) out[i] = parseInt(hex.slice(i * 2, i * 2 + 2), 16);
  return out;
};

const toHex = (b: Uint8Array) => Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');

async function sha256(...parts: Uint8Array[]): Promise<Uint8Array> {
  const all = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
  let at = 0;
  for (const p of parts) {
    all.set(p, at);
    at += p.length;
  }
  return new Uint8Array(await crypto.subtle.digest('SHA-256', all as BufferSource));
}

export const leafHashHex = async (leafData: string) =>
  toHex(await sha256(new Uint8Array([0]), new TextEncoder().encode(leafData)));

export interface ProofCheck {
  ok: boolean;
  /** Plain-English reason when not ok. */
  reason?: string;
}

export async function verifyInclusion(
  leafData: string,
  leafHashHexClaimed: string,
  index: number,
  size: number,
  proofHex: string[],
  rootHex: string
): Promise<ProofCheck> {
  if (!(index >= 0 && index < size)) return { ok: false, reason: 'The index is not inside the tree.' };
  const own = await leafHashHex(leafData);
  if (own !== leafHashHexClaimed) return { ok: false, reason: 'The leaf data does not give the leaf hash the server sent.' };
  const root = toBytes(rootHex);
  const proof = proofHex.map(toBytes);
  if (!root || proof.some((p) => p === null)) return { ok: false, reason: 'A hash in the proof is not a 64-character hex value.' };
  let fn = index;
  let sn = size - 1;
  let r = toBytes(own) as Uint8Array;
  for (const p of proof as Uint8Array[]) {
    if (sn === 0) return { ok: false, reason: 'The proof is longer than the tree allows.' };
    if (fn % 2 === 1 || fn === sn) {
      r = await sha256(new Uint8Array([1]), p, r);
      if (fn % 2 === 0) {
        while (fn % 2 === 0 && fn !== 0) {
          fn = Math.floor(fn / 2);
          sn = Math.floor(sn / 2);
        }
      }
    } else {
      r = await sha256(new Uint8Array([1]), r, p);
    }
    fn = Math.floor(fn / 2);
    sn = Math.floor(sn / 2);
  }
  if (sn !== 0 || toHex(r) !== toHex(root)) return { ok: false, reason: 'The proof does not lead to the root hash.' };
  return { ok: true };
}
