import { Button, DateTimeText, Dialog, ErrorPanel, Spinner } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { usePlatformClient } from "../api/client";
import { isAbort, problemOf, type ApiProblem } from "../api/errors";
import { userActivity, type ActivityOut, type UserOut } from "./usersApi";

/** The viewer's own time zone: users have no location (plan, Article 7). */
export const VIEWER_ZONE = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";

/** A user's activity log, newest first (FR-002-09). */
export function ActivityDialog({ user, onClose }: { user: UserOut; onClose: () => void }) {
  const client = usePlatformClient();
  const [rows, setRows] = useState<ActivityOut[] | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    userActivity(client, user.id, controller.signal).then(
      (page) => setRows(page.items),
      (err: unknown) => {
        if (!isAbort(err)) setError(problemOf(err));
      },
    );
    return () => controller.abort();
  }, [client, user.id, attempt]);

  return (
    <Dialog open title={`Activity: ${user.name}`} onClose={onClose} size="lg" footer={<Button onClick={onClose}>Close</Button>}>
      {error ? (
        <ErrorPanel title="Could not load the activity log" message={error.message} onRetry={() => setAttempt((a) => a + 1)} />
      ) : rows === null ? (
        <Spinner label="Loading activity" />
      ) : rows.length === 0 ? (
        <p>No activity yet.</p>
      ) : (
        <table className="ga-table">
          <caption className="ga-visually-hidden">Activity of {user.name}</caption>
          <thead>
            <tr>
              <th scope="col">When</th>
              <th scope="col">Action</th>
              <th scope="col">By</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id}>
                <td>
                  <DateTimeText value={row.at} timeZone={VIEWER_ZONE} />
                </td>
                <td>{row.action}</td>
                <td>{row.userName ?? "Support"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Dialog>
  );
}
