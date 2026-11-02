import React, { useEffect, useState } from 'react';
import type { PageImage } from '../../api/http';
import type { Box } from '../../api/live';
import { errorMessage } from '../../api/useApi';
import { boxStyle } from '../../lib/orient';
import { ErrorState } from '../../components/ui/ErrorState';
import { Skeleton } from '../../components/ui/Skeleton';

export type BoxTone = 'ok' | 'low' | 'flag' | 'changed' | 'unsure' | 'redacted';

export interface PageBox {
  id: string;
  box: Box;
  tone: BoxTone;
  label: string;
}

const TONE_CLASS: Record<BoxTone, string> = {
  ok: 'border-teal bg-teal/10',
  low: 'border-inconclusive bg-inconclusive/15',
  flag: 'border-altered bg-altered/10',
  changed: 'border-altered bg-altered/20',
  unsure: 'border-inconclusive bg-inconclusive/20 border-dashed',
  // drawn around the box, so it shows on a black bar too
  redacted: 'border-teal border-dashed outline-2 outline-offset-2 outline-teal',
};

/**
 * One page preview with boxes drawn on it. The preview needs the identity headers, so it is
 * fetched as a blob, not loaded by <img src>. Boxes are in pixels of the page as OCR saw it
 * (`width` x `height`, before EXIF rotation) and are turned like the preview.
 */
export const BoxedPage: React.FC<{
  load: () => Promise<PageImage>;
  /** Changes whenever `load` would fetch a different page. */
  loadKey: string;
  alt: string;
  width?: number;
  height?: number;
  boxes: PageBox[];
  selected?: string | null;
  onSelect?: (id: string) => void;
}> = ({ load, loadKey, alt, width, height, boxes, selected, onSelect }) => {
  const [image, setImage] = useState<{ url: string; orientation: number } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    let objectUrl: string | null = null;
    setImage(null);
    setProblem(null);
    load().then(
      (img) => {
        if (!alive) return;
        objectUrl = URL.createObjectURL(img.blob);
        setImage({ url: objectUrl, orientation: img.orientation });
      },
      (err: unknown) => alive && setProblem(errorMessage(err))
    );
    return () => {
      alive = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
    // `load` is a new function on every render; `loadKey` says when the page really changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loadKey]);

  if (problem) return <ErrorState title="Could not show the page" message={problem} />;
  if (!image) return <Skeleton height={480} aria-label="Loading page" />;
  return (
    <div className="relative border border-border rounded-lg overflow-hidden bg-surface">
      <img src={image.url} alt={alt} className="block w-full h-auto" />
      {width && height
        ? boxes.map((b) => {
            const style = boxStyle({ x0: b.box[1], y0: b.box[2], x1: b.box[3], y1: b.box[4] }, width, height, image.orientation);
            const cls = `absolute border-2 rounded-sm ${TONE_CLASS[b.tone]} ${selected === b.id ? 'ring-2 ring-navy ring-offset-1' : ''}`;
            return onSelect ? (
              <button key={`${b.id}-${b.box.join(',')}`} type="button" title={b.label} aria-label={b.label} onClick={() => onSelect(b.id)} style={style} className={cls} />
            ) : (
              <span key={`${b.id}-${b.box.join(',')}`} role="img" title={b.label} aria-label={b.label} style={style} className={cls} />
            );
          })
        : null}
    </div>
  );
};
