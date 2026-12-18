/** WCAG 2.x contrast helpers, used by the token tests. */

function channel(value: number): number {
  const c = value / 255;
  return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
}

export function relativeLuminance(hex: string): number {
  const m = /^#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex.trim());
  if (!m) throw new Error(`not a #rrggbb colour: ${hex}`);
  const [r, g, b] = [m[1]!, m[2]!, m[3]!].map((h) => channel(parseInt(h, 16)));
  return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
}

export function contrastRatio(a: string, b: string): number {
  const [hi, lo] = [relativeLuminance(a), relativeLuminance(b)].sort((x, y) => y - x);
  return (hi! + 0.05) / (lo! + 0.05);
}

/** Read the custom properties of the light and dark theme blocks of tokens.css. */
export function parseThemes(css: string): Record<"light" | "dark", Record<string, string>> {
  const out = { light: {}, dark: {} } as Record<"light" | "dark", Record<string, string>>;
  const block = /\[data-theme="(light|dark)"\]\s*\{([^}]*)\}/g;
  for (const match of css.matchAll(block)) {
    const theme = match[1] as "light" | "dark";
    for (const prop of match[2]!.matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)) {
      out[theme][prop[1]!] = prop[2]!.trim();
    }
  }
  return out;
}
