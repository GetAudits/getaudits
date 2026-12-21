import { createFakeHost } from "@getaudits/dev-host";
import { HostProvider, type Governance } from "@getaudits/host-contract";
import { ToastProvider } from "@getaudits/ui-kit";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { REQUIRED_FEATURES } from "../src/features";
import { contentTypeOf, fileProblem, kindOf, MAX_SIZE, renamed } from "../src/run/attachments/files";
import { OFFLINE, upload, type UploadDeps } from "../src/run/attachments/uploader";
import { MemoryStore } from "../src/run/queue";
import { RunPage } from "../src/run/RunPage";
import { MemoryFileStore, type WaitingFile } from "../src/run/store";
import { expectNoAxeViolations } from "./a11y";

// 009 T15: jsdom cannot draw on a canvas, so the stamp drawing is replaced; the rest is real.
const stamping = vi.hoisted(() => ({ result: null as Blob | null, lines: [] as string[][] }));
vi.mock("../src/shared/governance", async (actual) => ({
  ...(await actual<typeof import("../src/shared/governance")>()),
  drawStamp: async (_photo: Blob, lines: string[]) => {
    stamping.lines.push(lines);
    return stamping.result;
  },
}));
import { CO_A, fakeAudits, hex, LONDON, ME, problem } from "./fakeAudits";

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

function setup(
  options: { attachments?: Record<string, unknown>[]; post?: UploadDeps["post"]; applyAccept?: boolean; governance?: Governance } = {},
) {
  const fake = fakeAudits([], { audit: audit(options.attachments) });
  const host = createFakeHost({
    features: REQUIRED_FEATURES,
    apiClient: fake.apiClient,
    companies: [{ id: CO_A, name: "Company A", code: "A" }],
    ...(options.governance ? { governance: options.governance } : {}),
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

const STAMPING: Governance = {
  captureAtStart: "off",
  captureAtCompletion: "required",
  stampPhotos: true,
  galleryPhotoDetails: false,
  accuracyMeters: 25,
  dateFormat: "YYYY-MM-DD",
};

function fakeGeo(coords: { latitude: number; longitude: number; accuracy: number } | null) {
  const geo = {
    getCurrentPosition: vi.fn((ok: PositionCallback, fail?: PositionErrorCallback | null) => {
      if (coords) ok({ coords, timestamp: Date.parse("2026-12-18T10:00:00Z") } as GeolocationPosition);
      else fail?.({ code: 1, message: "denied" } as GeolocationPositionError);
    }),
  };
  Object.defineProperty(navigator, "geolocation", { value: geo, configurable: true });
  return geo;
}

describe("governance on the run screen (009 T15; FR-009-19)", () => {
  afterEach(() => {
    Reflect.deleteProperty(navigator, "geolocation");
    stamping.result = null;
    stamping.lines = [];
  });

  it("uploads the stamped photo and keeps the original, and offers both", async () => {
    fakeGeo({ latitude: 51.5072, longitude: -0.1276, accuracy: 12 });
    stamping.result = new Blob([new Uint8Array(1500)], { type: "image/jpeg" });
    const { user, fake, posted } = setup({ governance: STAMPING });
    await user.click(await screen.findByRole("radio", { name: /No/ }));
    await user.upload(screen.getByLabelText("Take photo"), photo("exit.png", "image/png"));
    const open = await screen.findByRole("button", { name: "Open exit.jpg" });
    expect(stamping.lines[0]![1]).toBe("51.50720, -0.12760 (within 12 m)");
    expect(stamping.lines[0]![0]).toMatch(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/);
    const added = fake.calls.find((c) => c.method === "POST" && c.path.endsWith("/attachments"))!.body;
    expect(added).toMatchObject({ fileName: "exit.jpg", contentType: "image/jpeg", size: 1500, original: { contentType: "image/png", size: 2000 } });
    expect(posted.map((p) => [p.fields.key, p.name])).toEqual([
      [`k/${hex(9001)}`, "exit.jpg"],
      [`k/${hex(9001)}-original`, "original-exit.jpg"],
    ]);
    await user.click(open);
    const dialog = await screen.findByRole("dialog", { name: "exit.jpg" });
    expect(within(dialog).getByRole("link", { name: "Open the photo as taken, before the stamp" }).getAttribute("href")).toBe(
      `https://files.example/${hex(9001)}-original`,
    );
  });

  it("opens the stamped photo when only the original's link fails (CodeAnt on #415)", async () => {
    fakeGeo({ latitude: 51.5072, longitude: -0.1276, accuracy: 12 });
    stamping.result = new Blob([new Uint8Array(1500)], { type: "image/jpeg" });
    const { user, fake } = setup({ governance: STAMPING });
    await user.click(await screen.findByRole("radio", { name: /No/ }));
    await user.upload(screen.getByLabelText("Take photo"), photo("exit.png", "image/png"));
    const open = await screen.findByRole("button", { name: "Open exit.jpg" });
    fake.failNext("GET", "/api/audits/attachments/", () => new Response(null, { status: 503 }), (call) => call.query.get("original") === "true");
    await user.click(open);
    const dialog = await screen.findByRole("dialog", { name: "exit.jpg" });
    expect(within(dialog).queryByRole("link", { name: "Open the photo as taken, before the stamp" })).toBeNull();
    expect(screen.queryByText("Could not load this file.")).toBeNull();
  });

  it("waits for the device's location once for a batch of photos (CodeAnt on #415)", async () => {
    const geo = fakeGeo({ latitude: 51.5072, longitude: -0.1276, accuracy: 12 });
    stamping.result = new Blob([new Uint8Array(1500)], { type: "image/jpeg" });
    const { user } = setup({ governance: STAMPING });
    await user.click(await screen.findByRole("radio", { name: /No/ }));
    await user.upload(screen.getByLabelText("Add file"), [photo("a.png", "image/png"), photo("b.png", "image/png")]);
    await screen.findByRole("button", { name: "Open b.jpg" });
    expect(stamping.lines).toHaveLength(2);
    expect(geo.getCurrentPosition).toHaveBeenCalledTimes(1);
  });

  it("says when a photo cannot be stamped and adds it as it is", async () => {
    fakeGeo(null);
    const { user, fake } = setup({ governance: STAMPING });
    await user.click(await screen.findByRole("radio", { name: /No/ }));
    await user.upload(screen.getByLabelText("Take photo"), photo());
    expect(await screen.findByText("exit.jpg could not be stamped on this device, so it was added without the date and place.")).toBeTruthy();
    expect(stamping.lines[0]![1]).toBe("Location not available");
    await screen.findByRole("button", { name: "Open exit.jpg" });
    const added = fake.calls.find((c) => c.method === "POST" && c.path.endsWith("/attachments"))!.body;
    expect(added.original).toBeUndefined();
  });

  it("sends the position at submit when the rules ask for it, and shows the service's refusal", async () => {
    const geo = fakeGeo({ latitude: 51.5072, longitude: -0.1276, accuracy: 60 });
    const { user, fake } = setup({ governance: { ...STAMPING, stampPhotos: false } });
    fake.failNext("POST", `/api/audits/audits/${ID}/submit`, () =>
      problem(422, "location_not_accurate", "Your location is accurate to 60 m; this audit needs 25 m or better to submit. Move to open sky and try again."),
    );
    await user.click(await screen.findByRole("radio", { name: /Yes/ }));
    await user.click(await screen.findByRole("button", { name: "Submit audit" }));
    expect(await screen.findByText(/Your location is accurate to 60 m/)).toBeTruthy();
    expect(geo.getCurrentPosition).toHaveBeenCalledTimes(1);
    const submitted = fake.calls.find((c) => c.method === "POST" && c.path.endsWith("/submit"))!.body;
    expect(submitted).toEqual({ position: { latitude: 51.5072, longitude: -0.1276, accuracyMeters: 60, capturedAt: "2026-12-18T10:00:00.000Z" } });
  });

  it("asks for no position when capture is off", async () => {
    const geo = fakeGeo({ latitude: 1, longitude: 2, accuracy: 5 });
    const { user, fake } = setup();
    await user.click(await screen.findByRole("radio", { name: /Yes/ }));
    await user.click(await screen.findByRole("button", { name: "Submit audit" }));
    await waitFor(() => expect(fake.calls.some((c) => c.path.endsWith("/submit"))).toBe(true));
    expect(geo.getCurrentPosition).not.toHaveBeenCalled();
  });
});
