import { Button, TextField } from "@getaudits/ui-kit";
import { useEffect, useRef, useState, type PointerEvent } from "react";
import { Tabs } from "@getaudits/ui-kit";
import { drawnToPng, PAD, typedToPng } from "./signatureImage";

/** Makes the PNG to upload; null while nothing is signed. */
export type SignatureMaker = (() => Promise<Blob>) | null;

export type SignaturePadProps = {
  onChange: (make: SignatureMaker) => void;
  error?: string;
  disabled?: boolean;
};

type Mode = "draw" | "type";

/**
 * A signature drawn on screen with a pointer, finger or pen, or typed as a name for people who
 * cannot draw (plan, Accessibility). Either way the service stores it as an image with the
 * approval.
 */
export function SignaturePad({ onChange, error, disabled }: SignaturePadProps) {
  const [mode, setMode] = useState<Mode>("draw");
  const [typed, setTyped] = useState("");
  const [inked, setInked] = useState(false);
  const canvas = useRef<HTMLCanvasElement>(null);
  const drawing = useRef(false);

  useEffect(() => {
    if (mode === "type") onChange(typed.trim() ? () => typedToPng(typed.trim()) : null);
    else onChange(inked && canvas.current ? () => drawnToPng(canvas.current!) : null);
    // onChange is the parent's state setter; only the signature itself decides what to report.
  }, [mode, typed, inked]);

  function point(e: PointerEvent<HTMLCanvasElement>) {
    const el = e.currentTarget;
    const box = el.getBoundingClientRect();
    return { x: ((e.clientX - box.left) * el.width) / (box.width || el.width), y: ((e.clientY - box.top) * el.height) / (box.height || el.height) };
  }
  function start(e: PointerEvent<HTMLCanvasElement>) {
    if (disabled) return;
    const ctx = e.currentTarget.getContext("2d");
    if (!ctx) return;
    drawing.current = true;
    e.currentTarget.setPointerCapture?.(e.pointerId);
    const p = point(e);
    ctx.lineWidth = 2.5;
    ctx.lineCap = "round";
    ctx.strokeStyle = "#111111";
    ctx.beginPath();
    ctx.moveTo(p.x, p.y);
  }
  function move(e: PointerEvent<HTMLCanvasElement>) {
    if (!drawing.current) return;
    const ctx = e.currentTarget.getContext("2d");
    if (!ctx) return;
    const p = point(e);
    ctx.lineTo(p.x, p.y);
    ctx.stroke();
  }
  function end() {
    if (!drawing.current) return;
    drawing.current = false;
    setInked(true);
  }
  function clear() {
    const el = canvas.current;
    const ctx = el?.getContext("2d");
    if (el && ctx) {
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, el.width, el.height);
    }
    setInked(false);
  }

  return (
    <fieldset className="ga-fieldset ga-signature" aria-describedby={error ? "signature-error" : undefined} disabled={disabled}>
      <legend>Your signature</legend>
      <Tabs
        label="How to sign"
        idPrefix="signature"
        tabs={[
          { key: "draw", label: "Draw" },
          { key: "type", label: "Type your name" },
        ]}
        value={mode}
        onChange={(next) => {
          // A new pad starts empty.
          setInked(false);
          setMode(next);
        }}
      />
      <div id="signature-panel" role="tabpanel" aria-labelledby={`signature-tab-${mode}`}>
        {mode === "draw" ? (
          <>
            <canvas
              ref={canvas}
              className="ga-signature__pad"
              width={PAD.width}
              height={PAD.height}
              role="img"
              aria-label={inked ? "Signature drawn" : "Signature area, empty. Draw with a mouse, finger or pen, or choose Type your name."}
              onPointerDown={start}
              onPointerMove={move}
              onPointerUp={end}
              onPointerLeave={end}
            />
            <Button size="sm" variant="ghost" onClick={clear} disabled={!inked}>
              Clear signature
            </Button>
          </>
        ) : (
          <TextField id="signature-name" label="Type your full name" hint="It is saved as your signature with this approval." value={typed} maxLength={120} onChange={(e) => setTyped(e.target.value)} />
        )}
      </div>
      {error ? (
        <p id="signature-error" className="ga-field__error" role="alert">
          {error}
        </p>
      ) : null}
    </fieldset>
  );
}
