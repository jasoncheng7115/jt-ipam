import { describe, expect, it } from "vitest";
import type { SunshineConfig } from "@/api/sunshineAdmin";
import { sameSunshineForm, sunshineForm, sunshineKeep, sunshineReason, sunshineStream } from "@/utils/sunshine";

const t = (k: string, p?: Record<string, unknown>) => (p ? `${k}:${JSON.stringify(p)}` : k);

const CFG = {
  revision: 4, enabled: false, base_port: 48000, max_width: 2560, max_height: 1440, max_fps: 120, max_bitrate_kbps: 40000,
  apps: [{ id: "a1b2", app_id: 9, name: "Steam", note: "", end_mode: "keep", keep_seconds: 600 }],
  users: [{ id: "u1", name: "ann" }, { id: "u2", name: "bob" }], groups: [{ id: "g1", name: "ops" }],
} as unknown as SunshineConfig;

describe("sunshine helpers", () => {
  it("writes durations the way people say them", () => {
    expect(sunshineKeep(t, 30)).toBe('sunshine.n_seconds:{"n":30}');
    expect(sunshineKeep(t, 90)).toBe('sunshine.n_seconds:{"n":90}');
    expect(sunshineKeep(t, 1800)).toBe('sunshine.n_minutes:{"n":30}');
    expect(sunshineKeep(t, 5400)).toBe('sunshine.n_minutes:{"n":90}');
    expect(sunshineKeep(t, 7200)).toBe('sunshine.n_hours:{"n":2}');
  });

  it("uses the player's texts for error codes and falls back to the raw reason", () => {
    const te = (k: string) => ["errors.sun_busy", "sunshine.end_idle"].includes(k);
    expect(sunshineReason(t, te, "sun_busy")).toBe("errors.sun_busy");
    expect(sunshineReason(t, te, "idle")).toBe("sunshine.end_idle");
    expect(sunshineReason(t, te, "something_new")).toBe("something_new");
    expect(sunshineReason(t, te, null)).toBe("");
  });

  it("describes the stream only once there is one", () => {
    expect(sunshineStream({ stream: null, stats: null })).toBe("");
    expect(sunshineStream({ stream: { codec: "hevc", width: 1920, height: 1080, fps: 60 }, stats: { kbps: 12340 } }))
      .toBe("HEVC · 1920×1080 · 60 fps · 12.3 Mbit/s");
  });

  it("starts a new PC enabled with the defaults", () => {
    expect(sunshineForm(null)).toMatchObject({ revision: 0, enabled: true, base_port: 47989, max_fps: 60, apps: [], user_ids: [] });
  });

  it("notices changed content but not a new revision or another order", () => {
    const a = sunshineForm(CFG);
    expect(a).toMatchObject({ revision: 4, enabled: false, base_port: 48000, user_ids: ["u1", "u2"], group_ids: ["g1"] });
    expect(sameSunshineForm(a, { ...sunshineForm(CFG), revision: 5, user_ids: ["u2", "u1"] })).toBe(true);
    expect(sameSunshineForm(a, { ...a, max_fps: 60 })).toBe(false);
    expect(sameSunshineForm(a, { ...a, apps: [{ ...a.apps[0], keep_seconds: 60 }] })).toBe(false);
    expect(sameSunshineForm(a, { ...a, group_ids: [] })).toBe(false);
    a.apps[0].note = "x";                       // 表單是自己的一份，不會改到載入的設定
    expect(CFG.apps[0].note).toBe("");
  });
});
