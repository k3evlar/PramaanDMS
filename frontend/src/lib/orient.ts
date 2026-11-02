/**
 * OCR boxes are in pixels of the page as stored, before EXIF rotation. A photo preview comes
 * back turned upright by its EXIF orientation (the server says which, 1 to 8), so each box is
 * turned the same way before it is drawn. Checked against Pillow's exif_transpose.
 */

export interface Rect {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

/** Size of the page after turning: orientations 5 to 8 swap width and height. */
export function turnedSize(width: number, height: number, orientation: number): { width: number; height: number } {
  return orientation >= 5 && orientation <= 8 ? { width: height, height: width } : { width, height };
}

/** A box [x0, y0, x1, y1] on a `width` x `height` stored page, in the turned page's pixels. */
export function turnBox(r: Rect, width: number, height: number, orientation: number): Rect {
  const { x0, y0, x1, y1 } = r;
  const w = width;
  const h = height;
  switch (orientation) {
    case 2: return { x0: w - x1, y0, x1: w - x0, y1 };
    case 3: return { x0: w - x1, y0: h - y1, x1: w - x0, y1: h - y0 };
    case 4: return { x0, y0: h - y1, x1, y1: h - y0 };
    case 5: return { x0: y0, y0: x0, x1: y1, y1: x1 };
    case 6: return { x0: h - y1, y0: x0, x1: h - y0, y1: x1 };
    case 7: return { x0: h - y1, y0: w - x1, x1: h - y0, y1: w - x0 };
    case 8: return { x0: y0, y0: w - x1, x1: y1, y1: w - x0 };
    default: return { ...r };
  }
}

/** CSS position of a box as shares of the turned page, so it fits any preview size. */
export function boxStyle(r: Rect, width: number, height: number, orientation: number) {
  const t = turnBox(r, width, height, orientation);
  const s = turnedSize(width, height, orientation);
  return {
    left: `${(t.x0 / s.width) * 100}%`,
    top: `${(t.y0 / s.height) * 100}%`,
    width: `${((t.x1 - t.x0) / s.width) * 100}%`,
    height: `${((t.y1 - t.y0) / s.height) * 100}%`,
  };
}
