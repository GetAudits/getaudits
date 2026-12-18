import { createContext, useContext, useMemo, useState, type ReactNode } from "react";

export type ThemeName = "light" | "dark";
export type ThemeChoice = ThemeName | "system";

type ThemeContextValue = { theme: ThemeName; choice: ThemeChoice; setTheme: (t: ThemeChoice) => void };

const ThemeContext = createContext<ThemeContextValue | null>(null);

function systemTheme(): ThemeName {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") return "light";
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export type ThemeProviderProps = { defaultTheme?: ThemeChoice; children: ReactNode };

/** Sets `data-theme` on its own wrapper so tokens.css applies the light or dark values. */
export function ThemeProvider({ defaultTheme = "system", children }: ThemeProviderProps) {
  const [choice, setTheme] = useState<ThemeChoice>(defaultTheme);
  const theme = choice === "system" ? systemTheme() : choice;
  const value = useMemo(() => ({ theme, choice, setTheme }), [theme, choice]);
  return (
    <ThemeContext.Provider value={value}>
      <div className="ga-theme" data-theme={theme}>
        {children}
      </div>
    </ThemeContext.Provider>
  );
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) throw new Error("useTheme must be used inside ThemeProvider");
  return ctx;
}

/** The active theme, or undefined outside a ThemeProvider. Used by portals to keep the theme. */
export function useOptionalTheme(): ThemeName | undefined {
  return useContext(ThemeContext)?.theme;
}
