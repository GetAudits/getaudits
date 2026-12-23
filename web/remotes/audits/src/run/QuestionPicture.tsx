import { Dialog } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";

/**
 * A question's reference picture in the run (019 FR-019-04): a thumbnail under the question text,
 * with the question's text as alternative text, opened full size on request. The link is
 * short-lived, so it is read when the question shows.
 */
export function QuestionPicture({ alt, load }: { alt: string; load: () => Promise<string> }) {
  const [url, setUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let live = true;
    setUrl(null);
    setFailed(false);
    load().then(
      (link) => live && setUrl(link),
      () => live && setFailed(true),
    );
    return () => {
      live = false;
    };
  }, [load]);

  if (failed) return <p className="ga-audits-picture__missing">Picture not available</p>;
  if (!url) return <span className="ga-audits-picture__placeholder" aria-hidden="true" />;
  return (
    <>
      <button
        type="button"
        className="ga-audits-picture"
        aria-label={`View picture full size: ${alt}`}
        onClick={() => setOpen(true)}
      >
        <img className="ga-audits-picture__thumb" src={url} alt={alt} />
      </button>
      <Dialog open={open} title={alt} onClose={() => setOpen(false)} size="lg" closeOnOverlayClick>
        <img className="ga-audits-picture__full" src={url} alt={alt} />
      </Dialog>
    </>
  );
}
