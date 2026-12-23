import { Button } from "@getaudits/ui-kit";
import { useEffect, useId, useRef, useState } from "react";
import { problemOf } from "../../api/errors";
import { pictureProblem, PICTURE_TYPES, type Picture, type PictureApi } from "./pictures";

/**
 * One reference picture for the question (019 FR-019-03): add, see, replace or remove it. The
 * file goes straight to private storage; the question keeps only its key and name.
 */
export function PictureField({
  picture,
  api,
  questionText,
  onChange,
}: {
  picture: Picture | null | undefined;
  api: PictureApi;
  questionText: string;
  onChange: (picture: Picture | null) => void;
}) {
  const inputId = `picture-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const input = useRef<HTMLInputElement>(null);
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setUrl(null);
    if (!picture) return;
    let live = true;
    api
      .link(picture.key)
      .then((link) => live && setUrl(link))
      .catch(() => live && setError("The picture cannot be shown right now."));
    return () => {
      live = false;
    };
  }, [api, picture]);

  const choose = async (file: File | undefined) => {
    if (!file) return;
    const problem = pictureProblem(file);
    if (problem) {
      setError(problem);
      return;
    }
    setError(undefined);
    setBusy(true);
    try {
      onChange(await api.upload(file));
    } catch (err) {
      setError(problemOf(err).message);
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
    }
  };

  return (
    <fieldset className="ga-builder__list-editor ga-forms-picture">
      <legend>Reference picture</legend>
      <p className="ga-forms-card__meta">Shown to the auditor under the question. JPEG, PNG or WebP, up to 10 MB.</p>
      {picture && (
        <figure className="ga-forms-picture__figure">
          {url ? (
            <img className="ga-forms-picture__img" src={url} alt={questionText || "Reference picture"} />
          ) : (
            <span className="ga-forms-picture__placeholder" aria-hidden="true" />
          )}
          <figcaption className="ga-forms-card__meta">{picture.name}</figcaption>
        </figure>
      )}
      <input
        ref={input}
        id={inputId}
        className="ga-visually-hidden"
        type="file"
        accept={PICTURE_TYPES.join(",")}
        aria-label={picture ? "Replace picture" : "Add picture"}
        onChange={(e) => void choose(e.target.files?.[0])}
      />
      <div className="ga-actions">
        <Button size="sm" loading={busy} onClick={() => input.current?.click()}>
          {picture ? "Replace picture" : "Add picture"}
        </Button>
        {picture && (
          <Button size="sm" variant="ghost" onClick={() => onChange(null)}>
            Remove picture
          </Button>
        )}
      </div>
      {error && (
        <p className="ga-field__error" role="alert">
          {error}
        </p>
      )}
    </fieldset>
  );
}
