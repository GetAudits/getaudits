import { describe, expect, it } from "vitest";
import { convertFiles, filesProblem } from "../src/chat/convert";
import { readEvents, type ChatEvent } from "../src/chat/stream";

const MB = 1024 * 1024;
const file = (name: string, type: string, size: number) => ({ name, type, size });

describe("filesProblem", () => {
  it("accepts one PDF, one Word file or up to five photos", () => {
    expect(filesProblem([file("a.pdf", "application/pdf", MB)])).toBeNull();
    expect(filesProblem([file("a.docx", "", MB)])).toBeNull();
    expect(filesProblem(Array.from({ length: 5 }, (_, i) => file(`p${i}.jpg`, "image/jpeg", MB)))).toBeNull();
  });

  it("refuses the rest with a reason", () => {
    expect(filesProblem([])).toBe("Choose a file to convert.");
    expect(filesProblem([file("a.pdf", "application/pdf", 21 * MB)])).toMatch(/a.pdf is too large/);
    expect(filesProblem([file("a.pdf", "application/pdf", 0)])).toBe("a.pdf is empty.");
    expect(filesProblem([file("a.pdf", "application/pdf", MB), file("b.pdf", "application/pdf", MB)])).toMatch(/one document at a time/);
    expect(filesProblem(Array.from({ length: 6 }, (_, i) => file(`p${i}.png`, "image/png", MB)))).toBe("Attach at most 5 photos.");
    expect(filesProblem([file("a.exe", "application/octet-stream", MB)])).toMatch(/a.exe cannot be converted/);
  });
});

describe("convertFiles", () => {
  it("uploads each file with its form and reports each step", async () => {
    const steps: string[] = [];
    const posted: string[] = [];
    const draft = await convertFiles(
      {
        start: async (list) => ({ id: "c1", uploads: list.map((f) => ({ fileName: f.fileName, key: f.fileName, upload: { url: "https://u.test/", fields: { key: f.fileName } } })) }),
        post: async (_url, fields) => {
          posted.push(fields.key!);
        },
        convert: async () => ({ name: "Draft", description: "", content: { sections: [] }, questionCount: 0, sectionCount: 0 }) as never,
      },
      [new File(["a"], "one.jpg", { type: "image/jpeg" }), new File(["b"], "two.jpg", { type: "image/jpeg" })],
      (s) => steps.push(s),
    );
    expect(draft.name).toBe("Draft");
    expect(posted).toEqual(["one.jpg", "two.jpg"]);
    expect(steps).toEqual(["Checking the files", "Uploading one.jpg", "Uploading two.jpg", "Converting into a checklist draft"]);
  });

  it("stops when the upload form is missing", async () => {
    await expect(
      convertFiles(
        { start: async () => ({ id: "c1", uploads: [{ fileName: "a.pdf", key: "k", upload: {} }] }), post: async () => {}, convert: async () => ({}) as never },
        [new File(["a"], "a.pdf", { type: "application/pdf" })],
        () => {},
      ),
    ).rejects.toThrow("The upload could not be prepared. Try again.");
  });
});

describe("readEvents", () => {
  it("joins lines split across chunks and skips unknown or broken lines", async () => {
    const text = '{"type":"start","conversationId":"c","title":"t"}\nnot json\n{"type":"mystery"}\n{"type":"text","text":"Hel';
    const rest = 'lo"}\n{"type":"reset"}';
    const enc = new TextEncoder();
    const body = new ReadableStream<Uint8Array>({
      start(ctrl) {
        ctrl.enqueue(enc.encode(text));
        ctrl.enqueue(enc.encode(rest));
        ctrl.close();
      },
    });
    const events: ChatEvent[] = [];
    await readEvents(body, (e) => events.push(e));
    expect(events.map((e) => e.type)).toEqual(["start", "text", "reset"]);
    expect(events[1]).toEqual({ type: "text", text: "Hello" });
  });
});
