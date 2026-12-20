/**
 * Turns a signature into the PNG the workflows service stores (FR-009-06; plan, Accessibility):
 * a drawing from the pad, or a typed name written out, the alternative for people who cannot
 * draw. Kept apart from the pad so tests, which have no canvas, can replace it.
 */
const WIDTH = 480;
const HEIGHT = 160;

function toPng(canvas: HTMLCanvasElement): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("The signature could not be saved as an image."))), "image/png");
  });
}

export function drawnToPng(canvas: HTMLCanvasElement): Promise<Blob> {
  return toPng(canvas);
}

export function typedToPng(name: string): Promise<Blob> {
  const canvas = document.createElement("canvas");
  canvas.width = WIDTH;
  canvas.height = HEIGHT;
  const ctx = canvas.getContext("2d");
  if (!ctx) return Promise.reject(new Error("The signature could not be saved as an image."));
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, WIDTH, HEIGHT);
  ctx.fillStyle = "#111111";
  ctx.font = "italic 40px Georgia, 'Times New Roman', serif";
  ctx.textBaseline = "middle";
  ctx.fillText(name, 24, HEIGHT / 2, WIDTH - 48);
  return toPng(canvas);
}

export const PAD = { width: WIDTH, height: HEIGHT };
