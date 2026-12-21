/**
 * The tenant's governance on the device (009 T15; FR-009-19; plan A10): where to ask for the
 * person's position, and the stamp drawn on photos. The service checks positions again; the
 * device only gathers them, so a refusal always comes with the service's own words.
 */
import type { Governance } from "@getaudits/host-contract";

/** What a session without governance (an older platform) means: nothing asked, nothing stamped. */
export const GOVERNANCE_DEFAULTS: Governance = {
  captureAtStart: "off",
  captureAtCompletion: "off",
  stampPhotos: false,
  galleryPhotoDetails: false,
  accuracyMeters: 100,
  dateFormat: "D MMM YYYY",
};

export function governanceOf(session: { governance?: Governance } | null | undefined): Governance {
  return session?.governance ?? GOVERNANCE_DEFAULTS;
}

export type Position = {
  latitude: number;
  longitude: number;
  accuracyMeters: number;
  capturedAt: string;
};

type Geo = Pick<Geolocation, "getCurrentPosition">;

/**
 * The device's position, or null when the browser has none, the person refused, or it took too
 * long. `maximumAgeMs` lets a recent fix stand in, for stamping photos in quick succession.
 */
export function capturePosition(
  geo: Geo | undefined = typeof navigator !== "undefined" ? navigator.geolocation : undefined,
  { timeoutMs = 20000, maximumAgeMs = 0 }: { timeoutMs?: number; maximumAgeMs?: number } = {},
): Promise<Position | null> {
  if (!geo) return Promise.resolve(null);
  return new Promise((resolve) => {
    geo.getCurrentPosition(
      (p) =>
        resolve({
          latitude: p.coords.latitude,
          longitude: p.coords.longitude,
          // The service refuses 0 and anything over 100 km; a device claiming 0 means "very close".
          accuracyMeters: Math.min(Math.max(p.coords.accuracy, 0.1), 100000),
          capturedAt: new Date(p.timestamp || Date.now()).toISOString(),
        }),
      () => resolve(null),
      { enableHighAccuracy: true, timeout: timeoutMs, maximumAge: maximumAgeMs },
    );
  });
}

/**
 * One position shared by photos taken close together: a batch waits for the device once, and a
 * fix stays in use for `ttlMs` (CodeAnt on #415).
 */
export function sharedPosition(
  capture: () => Promise<Position | null> = () => capturePosition(undefined, { timeoutMs: 8000, maximumAgeMs: 60000 }),
  ttlMs = 60000,
  now: () => number = Date.now,
): () => Promise<Position | null> {
  let at = Number.NEGATIVE_INFINITY;
  let pending: Promise<Position | null> | null = null;
  return () => {
    if (!pending || now() - at > ttlMs) {
      at = now();
      pending = capture();
    }
    return pending;
  };
}

/** The position to send for a moment the rules cover: none when capture is off. */
export async function positionFor(mode: Governance["captureAtStart"], geo?: Geo): Promise<Position | undefined> {
  if (mode === "off") return undefined;
  return (await capturePosition(geo)) ?? undefined;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const two = (n: number) => String(n).padStart(2, "0");

/** A date in the tenant's format (FR-009-20), from the device's local calendar. */
export function formatDate(d: Date, format: Governance["dateFormat"]): string {
  const day = d.getDate();
  const month = d.getMonth();
  const year = d.getFullYear();
  switch (format) {
    case "DD/MM/YYYY":
      return `${two(day)}/${two(month + 1)}/${year}`;
    case "MM/DD/YYYY":
      return `${two(month + 1)}/${two(day)}/${year}`;
    case "YYYY-MM-DD":
      return `${year}-${two(month + 1)}-${two(day)}`;
    default:
      return `${day} ${MONTHS[month]} ${year}`;
  }
}

/** The lines drawn on a stamped photo: date and time, then the place when one is known. */
export function stampLines(at: Date, format: Governance["dateFormat"], position: Position | null): string[] {
  const lines = [`${formatDate(at, format)} ${two(at.getHours())}:${two(at.getMinutes())}`];
  if (position) {
    lines.push(
      `${position.latitude.toFixed(5)}, ${position.longitude.toFixed(5)} (within ${Math.round(position.accuracyMeters)} m)`,
    );
  } else {
    lines.push("Location not available");
  }
  return lines;
}

/**
 * Draws the lines in a band along the bottom of the photo and returns it as a JPEG, or null when
 * the browser cannot decode the photo (HEIC in most browsers); the photo then goes up unstamped.
 */
export async function drawStamp(blob: Blob, lines: string[]): Promise<Blob | null> {
  if (typeof createImageBitmap !== "function" || typeof document === "undefined") return null;
  try {
    const bitmap = await createImageBitmap(blob);
    const canvas = document.createElement("canvas");
    canvas.width = bitmap.width;
    canvas.height = bitmap.height;
    const ctx = canvas.getContext("2d");
    if (!ctx) {
      bitmap.close();
      return null;
    }
    ctx.drawImage(bitmap, 0, 0);
    bitmap.close();
    const size = Math.max(14, Math.round(Math.min(canvas.width, canvas.height) / 28));
    const pad = Math.round(size / 2);
    const band = lines.length * (size + pad) + pad;
    ctx.fillStyle = "rgba(0, 0, 0, 0.6)";
    ctx.fillRect(0, canvas.height - band, canvas.width, band);
    ctx.fillStyle = "#ffffff";
    ctx.font = `${size}px sans-serif`;
    ctx.textBaseline = "top";
    lines.forEach((line, i) => ctx.fillText(line, pad, canvas.height - band + pad + i * (size + pad)));
    return await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.9));
  } catch {
    return null;
  }
}
