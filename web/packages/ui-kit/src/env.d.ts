// Ambient module types for CSS imports (side-effect imports and Vite `?raw` text imports).
// Kept free of imports so the wildcard declarations stay global; the jest-axe matcher type is in
// tests/vitest.d.ts.
declare module "*.css?raw" {
  const content: string;
  export default content;
}

declare module "*.css";
