import { BrandMark, Copyright } from "@getaudits/ui-kit";
import type { ReactNode } from "react";

/** Pages outside the shell (sign-in, loading, errors) still carry the brand mark and copyright. */
export function Centered({ children }: { children: ReactNode }) {
  return (
    <main className="ga-centered">
      <BrandMark size={32} />
      {children}
      <Copyright />
    </main>
  );
}
