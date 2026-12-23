/**
 * Question reference pictures (019 FR-019-03): the browser asks forms for a signed upload, posts
 * the file straight to private storage, and reads it back through a short-lived link.
 */
import type { FormsClient } from "../../api/client";
import { unwrap } from "../../api/errors";
import {
  pictureReadApiFormsChecklistsChecklistIdPicturesPictureIdGet,
  pictureUploadApiFormsChecklistsChecklistIdPicturesPost,
} from "../../api/generated/forms/sdk.gen";
import type { Picture } from "../../api/generated/forms/types.gen";
import { postForm } from "../../get-started/getStartedApi";

export type { Picture };
export type PictureApi = {
  upload: (file: File) => Promise<Picture>;
  link: (key: string) => Promise<string>;
};

export const PICTURE_TYPES: readonly Picture["contentType"][] = ["image/jpeg", "image/png", "image/webp"];
export const MAX_PICTURE_BYTES = 10 * 1024 * 1024;

/** Why a file cannot be a question picture, or undefined when it can. */
export function pictureProblem(file: File): string | undefined {
  if (!PICTURE_TYPES.includes(file.type as Picture["contentType"])) return "Choose a JPEG, PNG or WebP picture.";
  if (file.size > MAX_PICTURE_BYTES) return "The picture must be 10 MB or smaller.";
  return undefined;
}

export function pictureApi(client: FormsClient, checklistId: string, post: typeof postForm = postForm): PictureApi {
  return {
    async upload(file) {
      const contentType = file.type as Picture["contentType"];
      const made = await unwrap(
        pictureUploadApiFormsChecklistsChecklistIdPicturesPost({
          client,
          path: { checklist_id: checklistId },
          body: { fileName: file.name, contentType, size: file.size },
        }),
      );
      const upload = made.upload as { url: string; fields: Record<string, string> };
      await post(upload.url, upload.fields, file, file.name);
      return { key: made.key, name: file.name.slice(0, 200), contentType };
    },
    async link(key) {
      const pictureId = key.split("/").pop() ?? "";
      const out = await unwrap(
        pictureReadApiFormsChecklistsChecklistIdPicturesPictureIdGet({
          client,
          path: { checklist_id: checklistId, picture_id: pictureId },
        }),
      );
      return out.url;
    },
  };
}
