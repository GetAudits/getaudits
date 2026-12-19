/**
 * Attachment rules on the device (005 T15; FR-005-12; plan A10): which files are accepted, the
 * size and count limits the service also enforces, and shrinking large photos before upload.
 */

export const MAX_SIZE = 10 * 1024 * 1024;
export const MAX_PER_QUESTION = 20;

const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp", "image/heic", "image/heif"];
const FILE_TYPES = ["application/pdf"];

/** For the file inputs' `accept`. */
export const PHOTO_ACCEPT = PHOTO_TYPES.join(",");
export const FILE_ACCEPT = [...PHOTO_TYPES, ...FILE_TYPES].join(",");

const BY_EXTENSION: Record<string, string> = {
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  png: "image/png",
  webp: "image/webp",
  heic: "image/heic",
  heif: "image/heif",
  pdf: "application/pdf",
};

/** The content type to declare: the browser's, or from the extension when it gives none. */
export function contentTypeOf(file: { name: string; type: string }): string {
  if (file.type) return file.type === "image/heif" ? "image/heic" : file.type;
  const ext = file.name.split(".").pop()?.toLowerCase() ?? "";
  const found = BY_EXTENSION[ext] ?? "";
  return found === "image/heif" ? "image/heic" : found;
}

export function kindOf(contentType: string): "photo" | "file" | null {
  if (PHOTO_TYPES.includes(contentType)) return "photo";
  if (FILE_TYPES.includes(contentType)) return "file";
  return null;
}

/** Why a file cannot be added, or null. `count` is what the question already holds. */
export function fileProblem(file: { name: string; type: string; size: number }, count: number): string | null {
  if (!kindOf(contentTypeOf(file))) return `${file.name}: only photos (JPEG, PNG, WebP, HEIC) and PDF files can be added.`;
  if (file.size === 0) return `${file.name} is empty.`;
  if (file.size > MAX_SIZE) return `${file.name} is larger than 10 MB.`;
  if (count >= MAX_PER_QUESTION) return `A question can hold at most ${MAX_PER_QUESTION} attachments.`;
  return null;
}

/** Longest edge of a photo after shrinking; keeps uploads quick on site connections. */
export const MAX_EDGE = 2048;

/**
 * Shrinks a JPEG, PNG or WebP photo whose longest edge is over MAX_EDGE to a JPEG. HEIC and
 * files the browser cannot decode go up unchanged, and so does any photo that would not get
 * smaller.
 */
export async function downscale(blob: Blob, contentType: string): Promise<{ blob: Blob; contentType: string }> {
  const unchanged = { blob, contentType };
  if (!["image/jpeg", "image/png", "image/webp"].includes(contentType)) return unchanged;
  if (typeof createImageBitmap !== "function" || typeof document === "undefined") return unchanged;
  try {
    const bitmap = await createImageBitmap(blob);
    const longest = Math.max(bitmap.width, bitmap.height);
    if (longest <= MAX_EDGE) {
      bitmap.close();
      return unchanged;
    }
    const scale = MAX_EDGE / longest;
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(bitmap.width * scale);
    canvas.height = Math.round(bitmap.height * scale);
    canvas.getContext("2d")?.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close();
    const out = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.85));
    return out && out.size < blob.size ? { blob: out, contentType: "image/jpeg" } : unchanged;
  } catch {
    return unchanged;
  }
}

/** The file name to keep when a photo was converted to JPEG. */
export function renamed(name: string, contentType: string): string {
  if (contentType !== "image/jpeg") return name;
  return /\.jpe?g$/i.test(name) ? name : `${name.replace(/\.[^.]+$/, "")}.jpg`;
}

export function localId(): string {
  return `local-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}
