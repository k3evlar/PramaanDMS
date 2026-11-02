import type {
  IntegrityCheckResult,
  AccessRequest,
  AuditEntry,
  CaseRecord,
  DocumentType,
  Role,
  SealedDocument,
  VerificationRecord,
} from '../types';
import { sha256Hex } from '../lib/hash';
import { appendEntries, type NewEntry } from '../lib/ledger';
import { labelForKey, parseKeyValueText } from '../lib/parseFields';
import { verifyDocument } from '../lib/verify';
import { formatId, istDate, toISTIso } from '../lib/format';
import { PRESET_USERS } from '../store/sessionStore';

export const FIXTURES = {
  original: 'FIR_214_2026_original.txt',
  reformatted: 'FIR_214_2026_reformatted.txt',
  altered: 'FIR_214_2026_court_copy_altered.txt',
} as const;

export type FixtureLoader = (name: string) => Promise<Uint8Array>;

export interface SeedData {
  seededAt: string;
  cases: CaseRecord[];
  documents: SealedDocument[];
  verifications: VerificationRecord[];
  audit: AuditEntry[];
  accessRequests: AccessRequest[];
  /** Result of the most recent seeded integrity check. */
  lastIntegrityCheck: IntegrityCheckResult | null;
}

const STATIONS = {
  central: 'Central Police Station',
  sadar: 'Sadar Police Station',
  cyber: 'Cyber Crime Cell',
} as const;

const SHARMA = { id: 'USR-IO-2217', name: 'SI V. Sharma', badge: 'POL-2217' };

/** Where each actor works from; recorded on every ledger entry. */
const DEVICES: Record<string, string> = {
  [PRESET_USERS.IO.name]: 'Central PS · Workstation CPS-WS-07',
  [PRESET_USERS.SHO.name]: 'Central PS · SHO Office CPS-WS-01',
  [PRESET_USERS.COURT_CLERK.name]: 'CJM Court South · Registry REG-02',
  [PRESET_USERS.FORENSIC_ANALYST.name]: 'SFSL · Analysis Lab DF-03',
  [PRESET_USERS.AUDITOR.name]: 'Audit Cell · AUD-LT-11',
  [SHARMA.name]: 'Sadar PS · Workstation SPS-WS-03',
  System: 'Pramaan server',
};

export function deviceFor(actor: string): string {
  return DEVICES[actor] ?? 'Unregistered device';
}

const enc = (s: string) => new TextEncoder().encode(s);
const dec = (b: Uint8Array) => new TextDecoder().decode(b);
const kv = (pairs: Record<string, string>) =>
  Object.entries(pairs)
    .map(([k, v]) => `${k}: ${v}`)
    .join('\n') + '\n';

/** Formats an IST timestamp as dd/mm/yyyy hh:mm IST, as written inside documents. */
function docDate(iso: string): string {
  const [date, time] = iso.split('T');
  const [y, m, d] = date.split('-');
  return `${d}/${m}/${y} ${time.slice(0, 5)} IST`;
}

/** Re-renders a Key: Value document with upper-case keys and padded spacing, like a re-typed copy. */
function reformat(text: string): string {
  return parseKeyValueText(text)
    .map((f) => `${f.rawKey.toUpperCase()}:   ${f.rawValue}`)
    .join('\n') + '\n';
}

/** A small, deterministic stand-in for a scanned PDF or photo (binary, unparseable). */
function fakeBinary(kind: 'pdf' | 'jpg', label: string): Uint8Array {
  const header =
    kind === 'pdf'
      ? enc(`%PDF-1.7\n%âãÏÓ\n1 0 obj << /Title (${label}) >> endobj\n`)
      : new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 0x00, 0x10, 0x4a, 0x46, 0x49, 0x46, 0x00, ...enc(label)]);
  const body = new Uint8Array(512);
  let x = 2166136261;
  for (let i = 0; i < body.length; i++) {
    x = Math.imul(x ^ i, 16777619) >>> 0;
    body[i] = x & 0xff;
  }
  const out = new Uint8Array(header.length + body.length);
  out.set(header);
  out.set(body, header.length);
  return out;
}

interface DocSpec {
  caseId: string;
  firNumber: string;
  type: DocumentType;
  fileName: string;
  text: string;
  sealedAt: string;
  sealedBy: { name: string; role: Role; badge: string };
  station: string;
}

interface VerSpec {
  docIndex: number;
  at: string;
  by: Role;
  fileName: string;
  bytes: Uint8Array;
  mimeType: string;
  certificate?: boolean;
}

export async function buildSeed(loadFixture: FixtureLoader, now: Date = new Date()): Promise<SeedData> {
  const originalBytes = await loadFixture(FIXTURES.original);
  const alteredBytes = await loadFixture(FIXTURES.altered);
  const reformattedBytes = await loadFixture(FIXTURES.reformatted);

  /** IST timestamp `days` days and `hours` hours before now. */
  const ago = (days: number, hours = 0, minutes = 0) =>
    toISTIso(new Date(now.getTime() - ((days * 24 + hours) * 60 + minutes) * 60_000));

  const io = { name: PRESET_USERS.IO.name, role: 'IO' as Role, badge: PRESET_USERS.IO.badgeId };
  const sho = { name: PRESET_USERS.SHO.name, role: 'SHO' as Role, badge: PRESET_USERS.SHO.badgeId };
  const sharma = { name: SHARMA.name, role: 'IO' as Role, badge: SHARMA.badge };

  // ---------------------------------------------------------------- cases
  const cases: CaseRecord[] = [
    {
      id: 'CR-2026-0891',
      firNumber: '214/2026',
      title: 'Motorcycle theft near Sector 4 market',
      station: STATIONS.central,
      district: 'Dist. South',
      status: 'INVESTIGATION',
      assignedOfficer: io.name,
      assignedOfficerId: PRESET_USERS.IO.id,
      createdAt: istDate(2026, 8, 12, 21, 55),
      updatedAt: istDate(2026, 8, 12, 22, 10),
      complainant: 'Suresh Kumar Verma',
      accused: 'Unknown persons (approx. 2)',
      sections: ['BNS 303', 'BNS 317(2)'],
    },
    {
      id: 'CR-2026-0840',
      firNumber: '198/2026',
      title: 'House-breaking and theft, Civil Lines',
      station: STATIONS.sadar,
      district: 'Dist. South',
      status: 'CHARGE_SHEET_FILED',
      assignedOfficer: sharma.name,
      assignedOfficerId: SHARMA.id,
      createdAt: istDate(2026, 7, 28, 9, 40),
      updatedAt: istDate(2026, 7, 28, 10, 5),
      complainant: 'Meera Joshi',
      accused: 'Rakesh alias Raju (arrested)',
      sections: ['BNS 305', 'BNS 331(4)'],
    },
    {
      id: 'CR-2026-0775',
      firNumber: '142/2026',
      title: 'UPI fraud through cloned payment link',
      station: STATIONS.cyber,
      district: 'Dist. South',
      status: 'COURT_TRIAL',
      assignedOfficer: io.name,
      assignedOfficerId: PRESET_USERS.IO.id,
      createdAt: istDate(2026, 6, 3, 14, 20),
      updatedAt: istDate(2026, 6, 3, 15, 2),
      complainant: 'Anil Kapoor (Kapoor Traders)',
      accused: 'Holder of mobile no. ending 4471',
      sections: ['BNS 318(4)', 'IT Act 66D'],
    },
    {
      id: 'CR-2026-0710',
      firNumber: '115/2026',
      title: 'Chain snatching at Ring Road bus stop',
      station: STATIONS.central,
      district: 'Dist. South',
      status: 'CLOSED_DISPOSED',
      assignedOfficer: sho.name,
      assignedOfficerId: PRESET_USERS.SHO.id,
      createdAt: istDate(2026, 5, 10, 18, 45),
      updatedAt: istDate(2026, 5, 10, 19, 30),
      complainant: 'Lata Iyer',
      accused: 'Mohit Kumar (convicted)',
      sections: ['BNS 304'],
    },
  ];

  // ------------------------------------------------------------ documents
  const recoveryAt = ago(6, 3);
  const docSpecs: DocSpec[] = [
    {
      caseId: 'CR-2026-0710',
      firNumber: '115/2026',
      type: 'FIR',
      fileName: 'FIR_115_2026.txt',
      sealedAt: istDate(2026, 5, 10, 19, 30),
      sealedBy: sho,
      station: STATIONS.central,
      text: kv({
        fir_number: '115/2026',
        police_station: 'Central Police Station, Dist. South',
        incident_datetime: '10/05/2026 18:10 IST',
        place_of_occurrence: 'Ring Road bus stop, opposite Metro Gate 3',
        complainant: 'Lata Iyer',
        accused: 'One unknown male on a black scooter',
        penal_sections: 'BNS 304',
        property_details: 'Gold chain, approx. 18 g',
        investigating_officer: 'SHO M. Patel (POL-1002)',
        crime_narrative: 'Complainant reported that a man on a scooter snatched her gold chain while she waited at the bus stop.',
      }),
    },
    {
      caseId: 'CR-2026-0775',
      firNumber: '142/2026',
      type: 'FIR',
      fileName: 'FIR_142_2026.txt',
      sealedAt: istDate(2026, 6, 3, 15, 2),
      sealedBy: io,
      station: STATIONS.cyber,
      text: kv({
        fir_number: '142/2026',
        police_station: 'Cyber Crime Cell, Dist. South',
        incident_datetime: '01/06/2026 11:20 IST',
        place_of_occurrence: 'Online (payment link received over messaging app)',
        complainant: 'Anil Kapoor (Kapoor Traders)',
        accused: 'Holder of mobile no. ending 4471',
        penal_sections: 'BNS 318(4), IT Act 66D',
        property_details: 'Rs. 1,84,000 transferred in three UPI transactions',
        investigating_officer: 'Insp. K. Rao (POL-4491)',
        crime_narrative: 'Complainant paid a cloned supplier payment link and lost Rs. 1,84,000.',
      }),
    },
    {
      caseId: 'CR-2026-0775',
      firNumber: '142/2026',
      type: 'FORENSIC_LAB_REPORT',
      fileName: 'SFSL_DF_0613_report.txt',
      sealedAt: istDate(2026, 7, 15, 16, 40),
      sealedBy: io,
      station: STATIONS.cyber,
      text: kv({
        lab_reference: 'SFSL/DF/2026/0613',
        fir_number: '142/2026',
        exhibit_ids: 'EX-142-01, EX-142-02',
        findings: 'Payment link domain registered 2 days before the offence; same device ID used for all three transfers.',
        analyst: 'D. Sen (FOR-5519)',
      }),
    },
    {
      caseId: 'CR-2026-0840',
      firNumber: '198/2026',
      type: 'FIR',
      fileName: 'FIR_198_2026.txt',
      sealedAt: istDate(2026, 7, 28, 10, 5),
      sealedBy: sharma,
      station: STATIONS.sadar,
      text: kv({
        fir_number: '198/2026',
        police_station: 'Sadar Police Station, Dist. South',
        incident_datetime: '27/07/2026 02:15 IST',
        place_of_occurrence: 'House no. 12, Civil Lines',
        complainant: 'Meera Joshi',
        accused: 'Unknown',
        penal_sections: 'BNS 305, BNS 331(4)',
        property_details: 'Laptop, two mobile phones, Rs. 22,000 cash',
        investigating_officer: 'SI V. Sharma (POL-2217)',
        crime_narrative: 'House locked while family travelled; rear door found broken in the morning and valuables missing.',
      }),
    },
    {
      caseId: 'CR-2026-0840',
      firNumber: '198/2026',
      type: 'SEIZURE_MEMO',
      fileName: 'Seizure_memo_198_2026.txt',
      sealedAt: istDate(2026, 8, 2, 17, 25),
      sealedBy: sharma,
      station: STATIONS.sadar,
      text: kv({
        fir_number: '198/2026',
        police_station: 'Sadar Police Station, Dist. South',
        seizure_datetime: '02/08/2026 16:50 IST',
        place_of_occurrence: 'Rented room, Gali no. 4, Nehru Nagar',
        items_seized: 'Laptop (S/N 5CD2231XQ), one mobile phone',
        accused: 'Rakesh alias Raju',
        witnesses: 'Head Constable P. Singh, Shri Ramesh Gupta',
        investigating_officer: 'SI V. Sharma (POL-2217)',
      }),
    },
    {
      caseId: 'CR-2026-0891',
      firNumber: '214/2026',
      type: 'FIR',
      fileName: FIXTURES.original,
      sealedAt: istDate(2026, 8, 12, 22, 10),
      sealedBy: io,
      station: STATIONS.central,
      text: dec(originalBytes),
    },
    {
      caseId: 'CR-2026-0891',
      firNumber: '214/2026',
      type: 'WITNESS_DEPOSITION',
      fileName: 'Deposition_parking_attendant_214.txt',
      sealedAt: istDate(2026, 8, 14, 12, 30),
      sealedBy: io,
      station: STATIONS.central,
      text: kv({
        fir_number: '214/2026',
        deponent: 'Ramu Prasad, parking attendant, Sector 4 market',
        deposition_datetime: '14/08/2026 11:45 IST',
        statement_summary: 'Saw two young men push a red-black motorcycle out of Gate 2 at about 21:30 on 12/08/2026.',
        investigating_officer: 'Insp. K. Rao (POL-4491)',
      }),
    },
    {
      caseId: 'CR-2026-0840',
      firNumber: '198/2026',
      type: 'CHARGE_SHEET',
      fileName: 'Chargesheet_198_2026.txt',
      sealedAt: istDate(2026, 9, 20, 11, 0),
      sealedBy: sharma,
      station: STATIONS.sadar,
      text: kv({
        fir_number: '198/2026',
        court: 'Chief Judicial Magistrate, Dist. South',
        filing_date: '20/09/2026',
        accused: 'Rakesh alias Raju',
        penal_sections: 'BNS 305, BNS 331(4)',
        investigating_officer: 'SI V. Sharma (POL-2217)',
      }),
    },
    {
      caseId: 'CR-2026-0891',
      firNumber: '214/2026',
      type: 'SEIZURE_MEMO',
      fileName: 'Seizure_memo_214_2026.txt',
      sealedAt: recoveryAt,
      sealedBy: io,
      station: STATIONS.central,
      text: kv({
        fir_number: '214/2026',
        police_station: 'Central Police Station, Dist. South',
        seizure_datetime: docDate(ago(6, 5)),
        place_of_occurrence: 'Scrap yard behind Transport Nagar',
        items_seized: 'Hero Splendor Motorcycle, DL-04-AB-9821 (number plate removed)',
        witnesses: 'Constable A. Khan, Shri Dinesh Yadav',
        investigating_officer: 'Insp. K. Rao (POL-4491)',
      }),
    },
    {
      caseId: 'CR-2026-0775',
      firNumber: '142/2026',
      type: 'WITNESS_DEPOSITION',
      fileName: 'Deposition_bank_officer_142.txt',
      sealedAt: ago(0, 3, 20),
      sealedBy: io,
      station: STATIONS.cyber,
      text: kv({
        fir_number: '142/2026',
        deponent: 'Nodal officer, Union Bank, Dist. South branch',
        deposition_datetime: docDate(ago(0, 4)),
        statement_summary: 'Confirmed the three beneficiary accounts were opened with the same KYC documents.',
        investigating_officer: 'Insp. K. Rao (POL-4491)',
      }),
    },
  ];

  docSpecs.sort((a, b) => a.sealedAt.localeCompare(b.sealedAt));

  const documents: SealedDocument[] = [];
  const docBytes: Uint8Array[] = [];
  for (const [i, spec] of docSpecs.entries()) {
    const bytes = spec.fileName === FIXTURES.original ? originalBytes : enc(spec.text);
    docBytes.push(bytes);
    documents.push({
      id: formatId('DOC', i + 1),
      caseId: spec.caseId,
      firNumber: spec.firNumber,
      documentType: spec.type,
      language: 'English',
      fileName: spec.fileName,
      fileSize: bytes.length,
      mimeType: 'text/plain',
      sha256: await sha256Hex(bytes),
      sealedAt: spec.sealedAt,
      sealedBy: spec.sealedBy.name,
      sealedByRole: spec.sealedBy.role,
      sealedByBadge: spec.sealedBy.badge,
      station: spec.station,
      ledgerSeq: 0, // assigned once the ledger is built
      textContent: dec(bytes),
      fields: parseKeyValueText(dec(bytes)).map((f) => ({ key: f.key, label: labelForKey(f.key), value: f.value, confidence: null })),
    });
  }
  const docIndex = (fileName: string) => documents.findIndex((d) => d.fileName === fileName);
  const fir214 = docIndex(FIXTURES.original);
  const fir198 = docIndex('FIR_198_2026.txt');
  const fir142 = docIndex('FIR_142_2026.txt');
  const seizure198 = docIndex('Seizure_memo_198_2026.txt');
  const charge198 = docIndex('Chargesheet_198_2026.txt');
  const lab142 = docIndex('SFSL_DF_0613_report.txt');
  const seizure214 = docIndex('Seizure_memo_214_2026.txt');
  const depo214 = docIndex('Deposition_parking_attendant_214.txt');
  const depoBank = docIndex('Deposition_bank_officer_142.txt');
  const fir115 = docIndex('FIR_115_2026.txt');

  // -------------------------------------------------------- verifications
  const same = (i: number) => docBytes[i];
  const verSpecs: VerSpec[] = [
    { docIndex: charge198, at: ago(29, 2), by: 'COURT_CLERK', fileName: 'Chargesheet_198_2026.txt', bytes: same(charge198), mimeType: 'text/plain', certificate: true },
    { docIndex: fir198, at: ago(27, 5), by: 'COURT_CLERK', fileName: 'FIR_198_2026_certified_copy.txt', bytes: same(fir198), mimeType: 'text/plain' },
    { docIndex: seizure198, at: ago(25, 1), by: 'COURT_CLERK', fileName: 'Seizure_memo_198_retyped.txt', bytes: enc(reformat(dec(same(seizure198)))), mimeType: 'text/plain' },
    { docIndex: fir115, at: ago(20, 2), by: 'COURT_CLERK', fileName: 'FIR_115_2026_certified_copy.txt', bytes: same(fir115), mimeType: 'text/plain', certificate: true },
    { docIndex: lab142, at: ago(22, 6), by: 'FORENSIC_ANALYST', fileName: 'SFSL_DF_0613_report.txt', bytes: same(lab142), mimeType: 'text/plain' },
    { docIndex: fir142, at: ago(19, 3), by: 'COURT_CLERK', fileName: 'FIR_142_2026_court_bundle.txt', bytes: same(fir142), mimeType: 'text/plain', certificate: true },
    { docIndex: fir198, at: ago(16, 4), by: 'COURT_CLERK', fileName: 'FIR_198_2026_scan.pdf', bytes: fakeBinary('pdf', 'FIR 198/2026 scan'), mimeType: 'application/pdf' },
    { docIndex: depo214, at: ago(13, 2), by: 'IO', fileName: 'Deposition_parking_attendant_214.txt', bytes: same(depo214), mimeType: 'text/plain' },
    { docIndex: fir214, at: ago(11, 7), by: 'IO', fileName: FIXTURES.original, bytes: originalBytes, mimeType: 'text/plain' },
    { docIndex: lab142, at: ago(9, 1), by: 'COURT_CLERK', fileName: 'SFSL_report_142_retyped.txt', bytes: enc(reformat(dec(same(lab142)))), mimeType: 'text/plain' },
    { docIndex: fir214, at: ago(5, 2), by: 'COURT_CLERK', fileName: FIXTURES.reformatted, bytes: reformattedBytes, mimeType: 'text/plain' },
    { docIndex: seizure214, at: ago(4, 6), by: 'FORENSIC_ANALYST', fileName: 'Seizure_memo_214_2026.txt', bytes: same(seizure214), mimeType: 'text/plain' },
    { docIndex: seizure214, at: ago(4, 2), by: 'FORENSIC_ANALYST', fileName: 'Seizure_photo_214_recovery.jpg', bytes: fakeBinary('jpg', 'recovery photo'), mimeType: 'image/jpeg' },
    { docIndex: charge198, at: ago(3, 3), by: 'COURT_CLERK', fileName: 'Chargesheet_198_2026_copy.txt', bytes: same(charge198), mimeType: 'text/plain', certificate: true },
    { docIndex: fir214, at: ago(1, 4, 25), by: 'COURT_CLERK', fileName: FIXTURES.altered, bytes: alteredBytes, mimeType: 'text/plain' },
    { docIndex: fir142, at: ago(0, 2, 10), by: 'COURT_CLERK', fileName: 'FIR_142_2026_court_bundle.txt', bytes: same(fir142), mimeType: 'text/plain' },
    { docIndex: depoBank, at: ago(0, 0, 35), by: 'COURT_CLERK', fileName: 'Deposition_bank_officer_142.txt', bytes: same(depoBank), mimeType: 'text/plain' },
    { docIndex: seizure214, at: ago(0, 1, 5), by: 'IO', fileName: 'Seizure_memo_214_2026.txt', bytes: same(seizure214), mimeType: 'text/plain' },
  ];

  const verifications: VerificationRecord[] = [];
  for (const [i, spec] of verSpecs.entries()) {
    const doc = documents[spec.docIndex];
    const user = PRESET_USERS[spec.by];
    const outcome = verifyDocument({
      sealed: { sha256: doc.sha256, fields: doc.fields, bytes: docBytes[spec.docIndex] },
      submitted: { fileName: spec.fileName, mimeType: spec.mimeType, bytes: spec.bytes, sha256: await sha256Hex(spec.bytes) },
    });
    verifications.push({
      id: formatId('VER', i + 1),
      sealedDocumentId: doc.id,
      caseId: doc.caseId,
      firNumber: doc.firNumber,
      verdict: outcome.verdict,
      summary: outcome.summary,
      sealedFileName: doc.fileName,
      submittedFileName: spec.fileName,
      submittedFileSize: spec.bytes.length,
      submittedMimeType: spec.mimeType,
      sealedSha256: doc.sha256,
      submittedSha256: await sha256Hex(spec.bytes),
      firstDiffOffset: outcome.firstDiffOffset,
      fields: outcome.fields,
      normalizedDifferences: outcome.normalizedDifferences,
      submittedTextContent: outcome.submittedText,
      verifiedAt: spec.at,
      verifiedBy: user.name,
      verifiedByRole: user.role,
      verifierStation: user.station,
      ledgerSeq: 0,
      flaggedForInquiry: false,
      certificateIssued: spec.certificate && outcome.verdict === 'IDENTICAL' ? true : undefined,
    });
  }

  // ------------------------------------------------------ access requests
  const accessRequests: AccessRequest[] = [
    {
      id: 'REQ-0001',
      requestedBy: PRESET_USERS.FORENSIC_ANALYST.name,
      requestedById: PRESET_USERS.FORENSIC_ANALYST.id,
      requestorRole: 'FORENSIC_ANALYST',
      requestorStation: PRESET_USERS.FORENSIC_ANALYST.station,
      caseId: 'CR-2026-0775',
      firNumber: '142/2026',
      requestedAt: ago(24, 2),
      reason: 'Need the sealed FIR to cross-check exhibit numbers in lab report SFSL/DF/2026/0613.',
      status: 'APPROVED',
      decisionBy: PRESET_USERS.SHO.name,
      decisionAt: ago(23, 22),
      decisionReason: 'Approved for the duration of the lab analysis.',
    },
    {
      id: 'REQ-0002',
      requestedBy: SHARMA.name,
      requestedById: SHARMA.id,
      requestorRole: 'IO',
      requestorStation: STATIONS.sadar,
      caseId: 'CR-2026-0710',
      firNumber: '115/2026',
      requestedAt: ago(14, 5),
      reason: 'Checking whether the accused in FIR 115/2026 matches a suspect description.',
      status: 'DENIED',
      decisionBy: PRESET_USERS.SHO.name,
      decisionAt: ago(13, 20),
      decisionReason: 'Case is disposed. Request certified copies through the court instead.',
    },
    {
      id: 'REQ-0003',
      requestedBy: io.name,
      requestedById: PRESET_USERS.IO.id,
      requestorRole: 'IO',
      requestorStation: STATIONS.central,
      caseId: 'CR-2026-0840',
      firNumber: '198/2026',
      requestedAt: ago(2, 6),
      reason: 'Accused in FIR 198/2026 may be linked to the two-wheeler theft in FIR 214/2026. Need the seizure memo.',
      status: 'PENDING',
    },
    {
      id: 'REQ-0004',
      requestedBy: SHARMA.name,
      requestedById: SHARMA.id,
      requestorRole: 'IO',
      requestorStation: STATIONS.sadar,
      caseId: 'CR-2026-0891',
      firNumber: '214/2026',
      requestedAt: ago(0, 5, 40),
      reason: 'Recovered motorcycle may match a vehicle seen near Civil Lines. Requesting read access to FIR 214/2026.',
      status: 'PENDING',
    },
  ];

  // --------------------------------------------------------------- ledger
  type Pending = NewEntry & { link?: { kind: 'doc' | 'ver'; index: number } };
  const entry = (
    timestamp: string,
    actor: { name: string; role: Role | 'SYSTEM' },
    action: NewEntry['action'],
    target: string,
    details: string,
    station: string,
    caseId: string | null
  ): NewEntry => ({ timestamp, actor: actor.name, role: actor.role, action, target, details, device: deviceFor(actor.name), station, caseId });

  const userActor = (role: Role) => ({ name: PRESET_USERS[role].name, role });
  const pending: Pending[] = [
    entry(istDate(2026, 5, 1, 9, 0), { name: 'System', role: 'SYSTEM' }, 'LEDGER_INITIALIZED', 'LEDGER', 'Audit ledger initialised with genesis prevHash of 64 zeros.', 'Pramaan server', null),
  ];

  for (const c of cases) {
    const officer = c.assignedOfficer === sharma.name ? { name: sharma.name, role: 'IO' as Role } : c.assignedOfficer === sho.name ? userActor('SHO') : userActor('IO');
    pending.push(entry(c.createdAt, officer, 'CASE_CREATED', c.id, `Case registered for FIR ${c.firNumber}: ${c.title}.`, c.station, c.id));
  }

  documents.forEach((doc, index) => {
    pending.push({
      ...entry(doc.sealedAt, { name: doc.sealedBy, role: doc.sealedByRole }, 'DOCUMENT_SEALED', doc.id, `Sealed ${doc.fileName} (${doc.fileSize} bytes), SHA-256 ${doc.sha256}.`, doc.station, doc.caseId),
      link: { kind: 'doc', index },
    });
  });

  verifications.forEach((ver, index) => {
    const role = ver.verifiedByRole;
    pending.push({
      ...entry(ver.verifiedAt, userActor(role), 'VERIFICATION_EXECUTED', ver.id, `Verified ${ver.submittedFileName} against ${ver.sealedDocumentId}: ${ver.verdict}.`, ver.verifierStation, ver.caseId),
      link: { kind: 'ver', index },
    });
    if (ver.certificateIssued) {
      const at = toISTIso(new Date(new Date(ver.verifiedAt).getTime() + 6 * 60_000));
      pending.push(entry(at, userActor(role), 'CERTIFICATE_ISSUED', ver.id, `Verification certificate issued for ${ver.sealedDocumentId}.`, ver.verifierStation, ver.caseId));
    }
  });

  for (const req of accessRequests) {
    const requester = req.requestedBy === sharma.name ? { name: sharma.name, role: 'IO' as Role } : userActor(req.requestorRole);
    pending.push(entry(req.requestedAt, requester, 'ACCESS_REQUESTED', req.id, `Requested access to ${req.caseId} (FIR ${req.firNumber}): ${req.reason}`, req.requestorStation, req.caseId));
    if (req.status !== 'PENDING' && req.decisionAt) {
      pending.push(
        entry(req.decisionAt, userActor('SHO'), req.status === 'APPROVED' ? 'ACCESS_APPROVED' : 'ACCESS_DENIED', req.id, `${req.status === 'APPROVED' ? 'Approved' : 'Denied'} access for ${req.requestedBy}: ${req.decisionReason}`, STATIONS.central, req.caseId)
      );
    }
  }

  const auditor = userActor('AUDITOR');
  const auditStation = PRESET_USERS.AUDITOR.station;
  pending.push(entry(ago(28, 1), auditor, 'INTEGRITY_CHECK', 'LEDGER', 'Chain integrity check passed.', auditStation, null));
  pending.push(entry(ago(21, 2), auditor, 'INTEGRITY_CHECK', 'LEDGER', 'Chain integrity check passed.', auditStation, null));
  pending.push(entry(ago(21, 1), auditor, 'AUDIT_EXPORTED', 'LEDGER', 'Exported audit log as CSV (all entries).', auditStation, null));
  pending.push(entry(ago(17, 3), userActor('SHO'), 'SETTINGS_UPDATED', 'SETTINGS', 'OCR confidence threshold set to 90%.', STATIONS.central, null));
  pending.push(entry(ago(14, 2), auditor, 'INTEGRITY_CHECK', 'LEDGER', 'Chain integrity check passed.', auditStation, null));
  pending.push(entry(ago(7, 4), auditor, 'INTEGRITY_CHECK', 'LEDGER', 'Chain integrity check passed.', auditStation, null));
  pending.push(entry(ago(7, 3), auditor, 'AUDIT_EXPORTED', 'LEDGER', 'Exported audit log as CSV (filtered: Verification executed).', auditStation, null));
  pending.push(entry(ago(2, 1), auditor, 'INTEGRITY_CHECK', 'LEDGER', 'Chain integrity check passed.', auditStation, null));

  // The ledger is chronological; build it in timestamp order.
  const ordered = pending
    .map((p, i) => ({ p, i }))
    .sort((a, b) => new Date(a.p.timestamp).getTime() - new Date(b.p.timestamp).getTime() || a.i - b.i)
    .map((x) => x.p);

  // An integrity check verifies every entry before it.
  ordered.forEach((p, idx) => {
    if (p.action === 'INTEGRITY_CHECK') p.details = `Chain integrity check passed: ${idx} entries verified.`;
  });

  const audit = await appendEntries(
    [],
    ordered.map(({ link: _link, ...rest }) => rest)
  );
  ordered.forEach((p, idx) => {
    if (!p.link) return;
    const seq = audit[idx].seq;
    if (p.link.kind === 'doc') documents[p.link.index].ledgerSeq = seq;
    else verifications[p.link.index].ledgerSeq = seq;
  });

  const lastCheckEntry = [...audit].reverse().find((e) => e.action === 'INTEGRITY_CHECK');
  const lastIntegrityCheck: IntegrityCheckResult | null = lastCheckEntry
    ? {
        ok: true,
        checkedAt: lastCheckEntry.timestamp,
        entriesChecked: lastCheckEntry.seq - 1,
        headHash: audit[lastCheckEntry.seq - 2].entryHash,
        brokenAtSeq: null,
        reason: null,
      }
    : null;

  return { seededAt: toISTIso(now), cases, documents, verifications, audit, accessRequests, lastIntegrityCheck };
}
