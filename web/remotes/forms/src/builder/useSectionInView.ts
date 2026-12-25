import { useEffect, useState } from "react";

/** How far down the window a section's top may be and still count as the one being read. */
const READING_LINE = 200;

/**
 * The section being read: the last one whose top has passed the reading line, or the first. One
 * listener for the whole page, at most once a frame. `key` changes when the sections do.
 */
export function useSectionInView(key: string): string | null {
  const [id, setId] = useState<string | null>(null);
  useEffect(() => {
    let frame = 0;
    const look = () => {
      frame = 0;
      const all = [...document.querySelectorAll<HTMLElement>(".ga-builder__section[data-section]")];
      const passed = all.filter((el) => el.getBoundingClientRect().top < READING_LINE);
      setId((passed.at(-1) ?? all[0])?.dataset.section ?? null);
    };
    const later = () => {
      frame ||= requestAnimationFrame(look);
    };
    look();
    document.addEventListener("scroll", later, { capture: true, passive: true });
    window.addEventListener("resize", later);
    return () => {
      cancelAnimationFrame(frame);
      document.removeEventListener("scroll", later, { capture: true });
      window.removeEventListener("resize", later);
    };
  }, [key]);
  return id;
}
