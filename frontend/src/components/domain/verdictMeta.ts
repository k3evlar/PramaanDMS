import { CheckCircle2, Equal, OctagonAlert, CircleHelp, type LucideIcon } from 'lucide-react';
import type { Verdict } from '../../types';

export interface VerdictMeta {
  label: string;
  title: string;
  icon: LucideIcon;
  /** Tailwind classes. `text` uses the AA-adjusted shade; `solid` is the spec colour for dots, borders, icons. */
  text: string;
  bg: string;
  border: string;
  borderSoft: string;
  solid: string;
  bar: string;
}

export const VERDICT_META: Record<Verdict, VerdictMeta> = {
  IDENTICAL: {
    label: 'Identical',
    title: 'Cryptographically identical',
    icon: CheckCircle2,
    text: 'text-identical-text',
    bg: 'bg-identical-bg',
    border: 'border-identical',
    borderSoft: 'border-identical/40',
    solid: 'text-identical',
    bar: 'bg-identical',
  },
  EQUIVALENT: {
    label: 'Equivalent',
    title: 'Equivalent after normalization',
    icon: Equal,
    text: 'text-equivalent-text',
    bg: 'bg-equivalent-bg',
    border: 'border-equivalent',
    borderSoft: 'border-equivalent/40',
    solid: 'text-equivalent',
    bar: 'bg-equivalent',
  },
  MATERIALLY_ALTERED: {
    label: 'Materially altered',
    title: 'Tampering / mutation detected',
    icon: OctagonAlert,
    text: 'text-altered-text',
    bg: 'bg-altered-bg',
    border: 'border-altered',
    borderSoft: 'border-altered/40',
    solid: 'text-altered',
    bar: 'bg-altered',
  },
  INCONCLUSIVE: {
    label: 'Inconclusive',
    title: 'Inconclusive',
    icon: CircleHelp,
    text: 'text-inconclusive-text',
    bg: 'bg-inconclusive-bg',
    border: 'border-inconclusive',
    borderSoft: 'border-inconclusive/40',
    solid: 'text-inconclusive',
    bar: 'bg-inconclusive',
  },
};

export const VERDICT_ORDER: Verdict[] = ['IDENTICAL', 'EQUIVALENT', 'MATERIALLY_ALTERED', 'INCONCLUSIVE'];
