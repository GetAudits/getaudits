import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { REQUIRED_FEATURES } from "../src/features";
import { contentTypeOf, fileProblem, kindOf, MAX_SIZE, renamed } from "../src/run/attachments/files";
import { OFFLINE, upload, type UploadDeps } from "../src/run/attachments/uploader";
import { MemoryStore } from "../src/run/queue";
import { RunPage } from "../src/run/RunPage";
import { MemoryFileStore, type WaitingFile } from "../src/run/store";
import { expectNoAxeViolations } from "./a11y";
import { CO_A, fakeAudits, hex, LONDON, ME } from "./fakeAudits";

const ID = hex(3101);
const Q = hex(4101);
const YES = hex(5101);
const NO = hex(5102);

function audit(attachments: Record<string, unknown>[] = []) {
  return {
    id: ID,
    reportNo: "AUD-0010",
    status: "in_progress",
    revision: 1,
    checklistId: hex(21),
    checklistName: "Fire Safety",
    versionNumber: 1,
    companyId: CO_A,
    companyName: "Company A",
    location: { id: LONDON, name: "London site", code: "LON-1", timeZone: "Europe/London" },
    auditDate: "2026-12-18",
    auditorId: ME,
    auditorName: "Dev User",
    startedAt: "2026-12-18T09:00:00Z",
    departmentIds: [],
    setup: [],
    answers: {},
    attachments,
    content: {
      scoring: false,
      pages: [
        {
          id: hex(6101),
          title: "Kitchen",
          sections: [
            {
              id: hex(7101),
              title: "Fire exits",
              questions: [
                {
                  id: Q,
                  type: "single-choice",
                  text: "Is the exit clear?",
                  display: "radio",
                  options: [
                    { id: YES, label: "Yes", colour: "green" },
                    { id: NO, label: "No", colour: "red", requirePhoto: true },
                  ],
                },
              ],
            },
          ],
        },
      ],
    },
    score: 0,
    maxScore: 0,
    percentage: null,
    failedCount: 0,
    rating: "not_scored",
    reopenedCount: 0,
    archived: false,
  };
}

const photo = (name = "exit.jpg", type = "image/jpeg", size = 2000) => new File([new Uint8Array(size)], name, { type });

function setup(options: { attachments?: Record<string, unknown>[]; post?: UploadDeps["post"]; applyAccept?: boolean } = {}) {
  const fake = fakeAudits([], { audit: audit(options.attachments) });
  const host = createFakeHost({
    features: REQUIRED_FEATURES,
    apiClient: fake.apiClient,
    companies: [{ id: CO_A, name: "Company A", code: "A" }],
  }).host();
  const files = new MemoryFileStore();
  const posted: { url: string; fields: Record<string, string>; name: string }[] = [];
  const post = options.post ?? (async (url: string, fields: Record<string, string>, _blob: Blob, name: string) => void posted.push({ url, fields, name }));
  const user = userEvent.setup({ applyAccept: options.applyAccept ?? true });
  const view = render(
    <MemoryRouter initialEntries={[`/audits/${ID}`]}>
      <HostProvider value={host}>
        <ToastProvider>
          <Routes>
            <Route path="/audits/:auditId" element={<RunPage root="/audits/" store={new MemoryStore()} files={files} post={post} debounceMs={10} />} />
          </Routes>
        </ToastProvider>
      </HostProvider>
    </MemoryRouter>,
  );
  return { fake, user, view, files, posted };
}

describe("attachment rules", () => {
  it("accepts photos and PDF files up to 10 MB and 20 per question", () => {
    expect(kindOf("image/jpeg")).toBe("photo");
    expect(kindOf("image/heic")).toBe("photo");
    expect(kindOf("application/pdf")).toBe("file");
    expect(kindOf("image/gif")).toBeNull();
    expect(contentTypeOf({ name: "IMG_1.HEIC", type: "" })).toBe("image/heic");
    expect(contentTypeOf({ name: "shot.heif", type: "image/heif" })).toBe("image/heic");
    expect(fileProblem({ name: "a.gif", type: "image/gif", size: 10 }, 0)).toMatch(/only photos/);
    expect(fileProblem({ name: "a.jpg", type: "image/jpeg", size: 0 }, 0)).toMatch(/empty/);
    expect(fileProblem({ name: "a.jpg", type: "image/jpeg", size: MAX_SIZE + 1 }, 0)).toMatch(/10 MB/);
    expect(fileProblem({ name: "a.jpg", type: "image/jpeg", size: MAX_SIZE }, 19)).toBeNull();
    expect(fileProblem({ name: "a.jpg", type: "image/jpeg", size: 10 }, 20)).toMatch(/at most 20/);
    expect(renamed("shot.png", "image/jpeg")).toBe("shot.jpg");
    expect(renamed("shot.png", "image/png")).toBe("shot.png");
  });
});

describe("uploader", () => {
  const waiting: WaitingFile = {
    id: "local-1",
    auditId: ID,
    questionId: Q,
    kind: "photo",
    fileName: "exit.jpg",
    contentType: "image/jpeg",
    blob: new Blob([new Uint8Array(4)]),
    addedAt: "2026-12-18T10:00:00Z",
  };
  const created = {
    attachment: { id: hex(1), questionId: Q, kind: "photo" as const, fileName: "exit.jpg", contentType: "image/jpeg", size: 4, addedAt: "", state: "pending" as const },
    upload: { url: "https://files.example/upload", fields: { key: "k" } },
  };

  it("adds, posts and completes, and removes the half-made record when the post fails", async () => {
    const deps: UploadDeps = {
      add: vi.fn(async () => created),
      post: vi.fn(async () => undefined),
      complete: vi.fn(async () => ({ ...created.attachment, state: "stored" as const })),
      remove: vi.fn(async () => undefined),
    };
    expect((await upload(deps, waiting)).state).toBe("stored");
    expect(deps.add).toHaveBeenCalledWith(ID, { questionId: Q, kind: "photo", fileName: "exit.jpg", contentType: "image/jpeg", size: 4 });

    deps.post = vi.fn(async () => Promise.reject(OFFLINE));
    await expect(upload(deps, waiting)).rejects.toEqual(OFFLINE);
    expect(deps.remove).toHaveBeenCalledWith(hex(1));
  });
});

describe("attachments on the run screen", () => {
  it("takes a photo, uploads it, meets the photo requirement and opens it larger", async () => {
    const { user, fake, posted, view } = setup();
    await user.click(await screen.findByRole("radio", { name: /No/ }));
    expect(screen.getByText("This answer needs a photo.")).toBeTruthy();
    await user.upload(screen.getByLabelText("Take photo"), photo());
    const open = await screen.findByRole("button", { name: "Open exit.jpg" });
    expect(screen.queryByText("This answer needs a photo.")).toBeNull();
    expect(posted).toEqual([{ url: "https://files.example/upload", fields: { key: `k/${hex(9001)}` }, name: "exit.jpg" }]);
    expect((fake.audit!.attachments as { state: string }[])[0]!.state).toBe("stored");
    await expectNoAxeViolations(view.container);

    await user.click(open);
    const dialog = await screen.findByRole("dialog", { name: "exit.jpg" });
    expect(within(dialog).getByRole("img", { name: "exit.jpg" }).getAttribute("src")).toBe(`https://files.example/${hex(9001)}`);
    expect(within(dialog).getByRole("link", { name: "Open full size" })).toBeTruthy();
  });

  it("removes an attachment after confirming", async () => {
    const stored = { id: hex(8001), questionId: Q, kind: "file", fileName: "plan.pdf", contentType: "application/pdf", size: 900, addedAt: "2026-12-18T10:00:00Z", state: "stored" };
    const { user, fake } = setup({ attachments: [stored] });
    await user.click(await screen.findByRole("button", { name: "Remove plan.pdf" }));
    const confirm = await screen.findByRole("dialog", { name: "Remove attachment" });
    await user.click(within(confirm).getByRole("button", { name: "Remove" }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Open plan.pdf" })).toBeNull());
    expect((fake.audit!.attachments as { state: string }[])[0]!.state).toBe("removed");
  });

  it("keeps a photo on the device while offline and uploads it when the connection returns", async () => {
    let online = false;
    const sent: string[] = [];
    const post: UploadDeps["post"] = async (_u, _f, _b, name) => {
      if (!online) throw OFFLINE;
      sent.push(name);
    };
    const { user, files, fake } = setup({ post });
    await screen.findByRole("radio", { name: /No/ });
    await user.upload(screen.getByLabelText("Take photo"), photo("door.png", "image/png"));
    expect(await screen.findByText("Waiting to upload")).toBeTruthy();
    expect([...files.items.values()].map((f) => f.fileName)).toEqual(["door.png"]);
    // The half-made record was removed, so it does not count against the limit.
    await waitFor(() => expect((fake.audit!.attachments as { state: string }[]).every((a) => a.state === "removed")).toBe(true));
    online = true;
    act(() => {
      window.dispatchEvent(new Event("online"));
    });
    expect(await screen.findByRole("button", { name: "Open door.png" })).toBeTruthy();
    expect(sent).toEqual(["door.png"]);
    expect(files.items.size).toBe(0);
  });

  it("refuses files that are not photos or PDF and says why", async () => {
    const { user, posted } = setup({ applyAccept: false });
    await screen.findByRole("radio", { name: /No/ });
    await user.upload(screen.getByLabelText("Add file"), new File(["x"], "anim.gif", { type: "image/gif" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/anim.gif: only photos/);
    expect(posted).toEqual([]);
  });
});
