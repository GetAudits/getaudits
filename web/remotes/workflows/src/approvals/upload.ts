/**
 * The browser's form post of a signature to the file store (as the audits module uploads
 * attachments): the fields go first and the file last. The store checks the form's own limits.
 */
export async function postForm(url: string, fields: Record<string, string>, file: Blob, fileName: string): Promise<void> {
  const form = new FormData();
  for (const [k, v] of Object.entries(fields)) form.append(k, v);
  form.append("file", file, fileName);
  let res: Response;
  try {
    res = await fetch(url, { method: "POST", body: form });
  } catch {
    throw new Error("Could not reach the file store. Check your connection and try again.");
  }
  if (!res.ok) throw new Error("The file store did not accept the signature.");
}
