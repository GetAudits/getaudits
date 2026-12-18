import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

export type ToastTone = "info" | "success" | "error";

export type ToastInput = {
  message: string;
  tone?: ToastTone;
  /** Milliseconds before it closes; 0 keeps it until dismissed. Errors stay by default. */
  duration?: number;
};

type ToastItem = { id: number; message: string; tone: ToastTone };

export type ToastApi = { show: (toast: ToastInput) => number; dismiss: (id: number) => void };

const ToastContext = createContext<ToastApi | null>(null);

export const DEFAULT_TOAST_DURATION = 6000;

export type ToastProviderProps = { children: ReactNode; label?: string };

/** Holds the toast list and a polite live region, so screen readers announce new toasts. */
export function ToastProvider({ children, label = "Notifications" }: ToastProviderProps) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const nextId = useRef(1);
  const timers = useRef(new Map<number, ReturnType<typeof setTimeout>>());

  const dismiss = useCallback((id: number) => {
    const timer = timers.current.get(id);
    if (timer) clearTimeout(timer);
    timers.current.delete(id);
    setItems((list) => list.filter((t) => t.id !== id));
  }, []);

  const show = useCallback(
    ({ message, tone = "info", duration }: ToastInput) => {
      const id = nextId.current++;
      setItems((list) => [...list, { id, message, tone }]);
      const ms = duration ?? (tone === "error" ? 0 : DEFAULT_TOAST_DURATION);
      if (ms > 0) timers.current.set(id, setTimeout(() => dismiss(id), ms));
      return id;
    },
    [dismiss],
  );

  useEffect(() => {
    const map = timers.current;
    return () => {
      for (const timer of map.values()) clearTimeout(timer);
      map.clear();
    };
  }, []);

  const api = useMemo(() => ({ show, dismiss }), [show, dismiss]);

  return (
    <ToastContext.Provider value={api}>
      {children}
      <section className="ga-toasts" aria-label={label}>
        <ul className="ga-toasts__list" aria-live="polite" aria-relevant="additions text">
          {items.map((t) => (
            <li key={t.id} className={`ga-toast ga-toast--${t.tone}`}>
              <span className="ga-toast__message">{t.message}</span>
              <button
                type="button"
                className="ga-toast__close"
                aria-label="Dismiss notification"
                onClick={() => dismiss(t.id)}
              >
                <span aria-hidden="true">×</span>
              </button>
            </li>
          ))}
        </ul>
      </section>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastApi {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used inside ToastProvider");
  return ctx;
}
