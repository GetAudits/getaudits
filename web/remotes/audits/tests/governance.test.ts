import { describe, expect, it, vi } from "vitest";
import { capturePosition, formatDate, governanceOf, GOVERNANCE_DEFAULTS, positionFor, stampLines } from "../src/shared/governance";

// 009 T15 (FR-009-19, 20; plan A10): governance helpers on the device.

const geo = (coords: { latitude: number; longitude: number; accuracy: number } | null) => ({
  getCurrentPosition: vi.fn((ok: PositionCallback, fail?: PositionErrorCallback | null, options?: PositionOptions) => {
    void options;
    if (coords) ok({ coords, timestamp: Date.parse("2027-01-06T08:05:00Z") } as GeolocationPosition);
    else fail?.({ code: 1 } as GeolocationPositionError);
  }),
});

describe("governance helpers", () => {
  it("reads the defaults when the session has no governance", () => {
    expect(governanceOf({})).toEqual(GOVERNANCE_DEFAULTS);
    expect(governanceOf(null).captureAtStart).toBe("off");
  });

  it("writes dates in each of the four formats", () => {
    const d = new Date(2027, 0, 6, 8, 5);
    expect(formatDate(d, "D MMM YYYY")).toBe("6 Jan 2027");
    expect(formatDate(d, "DD/MM/YYYY")).toBe("06/01/2027");
    expect(formatDate(d, "MM/DD/YYYY")).toBe("01/06/2027");
    expect(formatDate(d, "YYYY-MM-DD")).toBe("2027-01-06");
  });

  it("stamps the date, time and place, or says the place is not available", () => {
    const at = new Date(2027, 0, 6, 8, 5);
    const here = { latitude: 22.572646, longitude: 88.36391, accuracyMeters: 7.6, capturedAt: "x" };
    expect(stampLines(at, "DD/MM/YYYY", here)).toEqual(["06/01/2027 08:05", "22.57265, 88.36391 (within 8 m)"]);
    expect(stampLines(at, "D MMM YYYY", null)).toEqual(["6 Jan 2027 08:05", "Location not available"]);
  });

  it("captures a high accuracy position, or null when refused or unsupported", async () => {
    const g = geo({ latitude: 1.5, longitude: 2.5, accuracy: 0 });
    expect(await capturePosition(g)).toEqual({ latitude: 1.5, longitude: 2.5, accuracyMeters: 0.1, capturedAt: "2027-01-06T08:05:00.000Z" });
    expect(g.getCurrentPosition.mock.calls[0]![2]).toMatchObject({ enableHighAccuracy: true, maximumAge: 0 });
    expect(await capturePosition(geo(null))).toBeNull();
    expect(await capturePosition(undefined)).toBeNull();
  });

  it("asks for a position only when the rule is not off", async () => {
    const g = geo({ latitude: 1, longitude: 2, accuracy: 10 });
    expect(await positionFor("off", g)).toBeUndefined();
    expect(g.getCurrentPosition).not.toHaveBeenCalled();
    expect(await positionFor("optional", g)).toMatchObject({ accuracyMeters: 10 });
    expect(await positionFor("required", geo(null))).toBeUndefined();
  });
});
