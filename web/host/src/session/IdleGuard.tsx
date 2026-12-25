import { Button, Dialog } from "@getaudits/ui-kit";
import { useEffect, useRef, useState } from "react";
import { ACTIVITY_KEY, IDLE_MINUTES, idleLeft, markActive, readActivity } from "./activity";
import { useSession } from "./SessionProvider";

const CHECK_MS = 5_000;
const WARN_MS = 60_000;
const EVENTS = ["pointerdown", "pointermove", "keydown", "wheel", "touchmove"] as const;

/**
 * Signs the person out after the organisation's minutes without activity (Governance, Sign-in;
 * 15 unless changed). Activity in any tab counts for all of them, and signing out in one signs
 * out the others. A minute before the end a dialog offers to stay.
 */
export default function IdleGuard() {
  const { state, signOut } = useSession();
  const minutes =
    (state.status === "ready" && state.me.governance?.sessionIdleMinutes) || IDLE_MINUTES;
  const [warned, setWarned] = useState(false);
  const warnedRef = useRef(false);

  useEffect(() => {
    let marked = 0;
    let ended = false;
    markActive(minutes);

    const check = () => {
      if (ended) return;
      const held = readActivity();
      const left = held ? idleLeft(held) : 0;
      if (left <= 0) {
        ended = true;
        // No record means another tab signed out; it is not an idle sign-out here.
        void signOut(held ? "idle" : undefined);
        return;
      }
      warnedRef.current = left <= WARN_MS;
      setWarned(warnedRef.current);
    };
    const active = () => {
      // Once the dialog is up only its own answer counts, so a nudged mouse does not hide it.
      if (warnedRef.current || Date.now() - marked < CHECK_MS) return;
      // A computer that slept past the limit is not brought back by the first touch.
      check();
      if (ended || warnedRef.current) return;
      marked = Date.now();
      markActive(minutes);
    };
    const stored = (e: StorageEvent) => {
      if (e.key === ACTIVITY_KEY || e.key === null) check();
    };

    const timer = window.setInterval(check, CHECK_MS);
    for (const name of EVENTS)
      window.addEventListener(name, active, { capture: true, passive: true });
    document.addEventListener("visibilitychange", check);
    window.addEventListener("storage", stored);
    return () => {
      window.clearInterval(timer);
      for (const name of EVENTS) window.removeEventListener(name, active, { capture: true });
      document.removeEventListener("visibilitychange", check);
      window.removeEventListener("storage", stored);
    };
  }, [minutes, signOut]);

  const stay = () => {
    markActive(minutes);
    warnedRef.current = false;
    setWarned(false);
  };

  return (
    <Dialog open={warned} title="Are you still there?" onClose={stay} size="sm">
      <p>
        {`Nobody has used GetAudits here for almost ${minutes} minutes. You will be signed out in less than a minute, and anything not saved will be lost.`}
      </p>
      <div className="ga-actions">
        <Button variant="primary" onClick={stay}>
          Stay signed in
        </Button>
        <Button onClick={() => void signOut()}>Sign out</Button>
      </div>
    </Dialog>
  );
}
