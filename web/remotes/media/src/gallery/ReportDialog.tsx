import { Button, Dialog, FormErrors, TextField, useToast } from "@getaudits/ui-kit";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { useMediaClient } from "../api/client";
import { problemOf, unwrap, type ApiProblem } from "../api/errors";
import { createReportApiMediaReportsPost } from "../api/generated/media";
import type { FilterUsed, MediaItem } from "../api/generated/media/types.gen";

/** The most items one media report holds (FR-009-12); the service refuses more. */
export const MAX_ITEMS = 200;
const TITLE_MAX = 120;

type Props = {
  open: boolean;
  root: string;
  items: MediaItem[];
  filters: FilterUsed[];
  onClose: () => void;
  onMade: () => void;
};

/**
 * Names and asks for a media report of the selected items (FR-009-12). The PDF is made in the
 * background; the person follows it on the media reports page.
 */
export function ReportDialog({ open, root, items, filters, onClose, onMade }: Props) {
  const client = useMediaClient();
  const toast = useToast();
  const navigate = useNavigate();
  const titleRef = useRef<HTMLInputElement>(null);
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const [titleError, setTitleError] = useState("");

  useEffect(() => {
    if (open) {
      setTitle("");
      setProblem(null);
      setTitleError("");
    }
  }, [open]);

  async function submit() {
    const name = title.trim();
    if (!name) {
      setTitleError("Enter a title.");
      titleRef.current?.focus();
      return;
    }
    setBusy(true);
    setProblem(null);
    try {
      await unwrap(createReportApiMediaReportsPost({ client, body: { title: name, itemIds: items.map((i) => i.id), filters } }));
      toast.show({ tone: "success", message: "Media report requested. It will be ready to download shortly." });
      onMade();
      navigate(`${root}reports`);
    } catch (err) {
      const p = problemOf(err);
      setProblem(p);
      setTitleError(p.fieldErrors.title ?? "");
    } finally {
      setBusy(false);
    }
  }

  const count = items.length;
  return (
    <Dialog
      open={open}
      title="Make media report"
      description={`A PDF with a cover page and one page for each of the ${count === 1 ? "1 selected item" : `${count} selected items`}.`}
      onClose={onClose}
      initialFocusRef={titleRef}
      dismissDisabled={busy}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button onClick={submit} loading={busy} disabled={count === 0 || count > MAX_ITEMS}>
            Make report
          </Button>
        </>
      }
    >
      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        {problem && !titleError ? <FormErrors errors={[{ message: problem.message }]} /> : null}
        <TextField
          ref={titleRef}
          id="media-report-title"
          label="Title"
          required
          maxLength={TITLE_MAX}
          value={title}
          error={titleError || undefined}
          onChange={(e) => {
            setTitle(e.target.value);
            setTitleError("");
          }}
        />
        {filters.length > 0 ? (
          <>
            <p>The cover lists the filters in use:</p>
            <ul>
              {filters.map((f) => (
                <li key={f.label}>
                  {f.label}: {f.value}
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p>No filters are in use, so the cover lists none.</p>
        )}
        <p>
          Reports are kept for 30 days on the <Link to={`${root}reports`}>media reports</Link> page.
        </p>
      </form>
    </Dialog>
  );
}
