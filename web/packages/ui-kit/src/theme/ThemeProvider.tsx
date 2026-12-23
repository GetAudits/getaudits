import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

export type ThemeName = "light" | "dark";
export type ThemeChoice = ThemeName | "system";
/** Comfortable is the default; compact tightens control heights and row padding (014). */
export type Density = "comfortable" | "compact";

type ThemeContextValue = {
  theme: ThemeName;
  choice: ThemeChoice;
  setTheme: (t: ThemeChoice) => void;
  density: Density;
  setDensity: (d: Density) => void;
};

const ThemeContext = createContext<ThemeContextValue | null>(null);

const DARK_QUERY = "(prefers-color-scheme: dark)";

function canMatch(): boolean {
  return typeof window !== "undefined" && typeof window.matchMedia === "function";
}

function systemTheme(): ThemeName {
  return canMatch() && window.matchMedia(DARK_QUERY).matches ? "dark" : "light";
}

export type ThemeProviderProps = { defaultTheme?: ThemeChoice; defaultDensity?: Density; children: ReactNode };

/**
 * Sets `data-theme` (and `data-density` when compact) on its own wrapper so tokens.css applies
 * the matching values. "system" follows the device, also when it changes while the page is open.
 */
export function ThemeProvider({ defaultTheme = "system", defaultDensity = "comfortable", children }: ThemeProviderProps) {
  const [choice, setTheme] = useState<ThemeChoice>(defaultTheme);
  const [density, setDensity] = useState<Density>(defaultDensity);
  const [device, setDevice] = useState<ThemeName>(systemTheme);
  useEffect(() => {
    if (choice !== "system" || !canMatch()) return;
    const query = window.matchMedia(DARK_QUERY);
    const follow = () => setDevice(query.matches ? "dark" : "light");
    follow();
    query.addEventListener?.("change", follow);
    return () => query.removeEventListener?.("change", follow);
  }, [choice]);
  const theme = choice === "system" ? device : choice;
  const value = useMemo(() => ({ theme, choice, setTheme, density, setDensity }), [theme, choice, density]);
  return (
    <ThemeContext.Provider value={value}>
      <div className="ga-theme" data-theme={theme} data-density={density === "compact" ? "compact" : undefined}>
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

/** The active density, or undefined outside a ThemeProvider. Used by portals to keep it. */
export function useOptionalDensity(): Density | undefined {
  return useContext(ThemeContext)?.density;
}
