import { describe, expect, it } from "vitest";
import {
  Channel, GamepadType, buildAbsMouse, buildGamepadArrival, buildGamepadState, buildHWheel, buildKey, buildKeyframeRequest,
  buildMouseButton, buildRelMouse, buildText, buildWheel, isProbe, parseBinary, parseText, startMessage,
} from "../protocol";
import {
  audioMsg, controlMsg, decodeClient, hex, hostEndMsg, rumbleMsg, triggerMsg, unhex, VECTORS, videoMsg,
} from "./wire";

const buf = (u: Uint8Array) => u.buffer.slice(u.byteOffset, u.byteOffset + u.byteLength);

describe("4.2 測試向量：播放器送出的（編碼）", () => {
  it.each([
    ["要求關鍵畫格", buildKeyframeRequest(), VECTORS.keyframe],
    ["相對移動 (1, 0)", buildRelMouse(1, 0), VECTORS.rel_1_0],
    ["相對移動 (-1, -2)", buildRelMouse(-1, -2), VECTORS.rel_neg],
    ["絕對位置 (0, 1)", buildAbsMouse(0, 1, 1000, 1000), VECTORS.abs_0_1],
    ["左鍵按下", buildMouseButton(1, true), VECTORS.left_down],
    ["左鍵放開", buildMouseButton(1, false), VECTORS.left_up],
    ["垂直滾輪 +120", buildWheel(120), VECTORS.wheel_up],
    ["水平滾輪 +10", buildHWheel(10), VECTORS.hwheel_10],
    ["按下 A，Ctrl", buildKey(0x41, true, 2), VECTORS.ctrl_a_down],
    ["放開 A，Shift", buildKey(0x41, false, 1), VECTORS.shift_a_up],
    ["文字 hello", buildText(new TextEncoder().encode("hello")), VECTORS.text_hello],
    ["手把 1 接上", buildGamepadArrival({ id: 1, type: GamepadType.PlayStation, caps: 1, buttons: 0x7000 }),
      VECTORS.pad_arrival],
    ["手把 0 狀態", buildGamepadState({
      id: 0, mask: 1, buttons: 0x1000 | 0x8000 | 0x00040000, lt: 2, rt: 3, lx: 4, ly: 5, rx: 6, ry: 7,
    }), VECTORS.pad_state],
  ])("%s", (_name, got, want) => {
    expect(hex(got)).toBe(want);
  });
});

describe("4.2 測試向量：反方向（照規格解回來）", () => {
  it.each([
    [VECTORS.keyframe, { t: "keyframe" }],
    [VECTORS.rel_1_0, { t: "rel", dx: 1, dy: 0 }],
    [VECTORS.rel_neg, { t: "rel", dx: -1, dy: -2 }],
    [VECTORS.abs_0_1, { t: "abs", x: 0, y: 1, w: 1000, h: 1000 }],
    [VECTORS.left_down, { t: "button", down: true, button: 1 }],
    [VECTORS.left_up, { t: "button", down: false, button: 1 }],
    [VECTORS.wheel_up, { t: "wheel", v: 120 }],
    [VECTORS.hwheel_10, { t: "hwheel", v: 10 }],
    [VECTORS.ctrl_a_down, { t: "key", down: true, vk: 0x41, mods: 2 }],
    [VECTORS.shift_a_up, { t: "key", down: false, vk: 0x41, mods: 1 }],
    [VECTORS.text_hello, { t: "text", text: "hello" }],
    [VECTORS.pad_arrival, { t: "arrival", id: 1, type: 2, caps: 1, buttons: 0x7000 }],
    [VECTORS.pad_state, { t: "pad", id: 0, mask: 1, buttons: 0x49000, lt: 2, rt: 3, lx: 4, ly: 5, rx: 6, ry: 7 }],
  ])("%s", (bytes, want) => {
    expect(decodeClient(unhex(bytes))).toEqual(want);
  });
});

describe("4.2 測試向量：播放器收到的", () => {
  it("手把 1 震動", () => {
    expect(parseBinary(buf(unhex(VECTORS.rx_rumble)))).toEqual({ kind: "rumble", id: 1, low: 2, high: 3 });
    expect(hex(rumbleMsg(1, 2, 3))).toBe(VECTORS.rx_rumble);
  });
  it("手把 1 扳機震動", () => {
    expect(parseBinary(buf(unhex(VECTORS.rx_trigger)))).toEqual({ kind: "triggerRumble", id: 1, left: 2, right: 3 });
    expect(hex(triggerMsg(1, 2, 3))).toBe(VECTORS.rx_trigger);
  });
  it("主機正常結束，4 bytes big-endian", () => {
    expect(parseBinary(buf(unhex(VECTORS.rx_end_ok)))).toEqual({ kind: "hostEnd", reason: 0x80030023 });
    expect(hex(hostEndMsg(0x80030023))).toBe(VECTORS.rx_end_ok);
  });
  it("主機結束，短原因碼", () => {
    expect(parseBinary(buf(unhex(VECTORS.rx_end_short)))).toEqual({ kind: "hostEnd", reason: 2 });
  });
});

describe("影像、聲音、探測", () => {
  it("影像：旗標、big-endian 時間戳、資料", () => {
    const m = parseBinary(buf(videoMsg(true, 0xfffffffe, unhex("00 00 00 01 67"))));
    expect(m).toMatchObject({ kind: "video", key: true, ts: 0xfffffffe });
    expect(m?.kind === "video" && hex(m.data)).toBe("00 00 00 01 67");
    expect(parseBinary(buf(videoMsg(false, 1, unhex("aa"))))).toMatchObject({ key: false, ts: 1 });
  });
  it("聲音：第 2 個 byte 起是 Opus 封包", () => {
    const m = parseBinary(buf(audioMsg(unhex("fc 01 02"))));
    expect(m?.kind === "audio" && hex(m.data)).toBe("fc 01 02");
  });
  it("探測", () => {
    const p = unhex("10 01 02 03");
    expect(isProbe(buf(p))).toBe(true);
    expect(parseBinary(buf(p))).toEqual({ kind: "probe" });
    expect(isProbe(new ArrayBuffer(0))).toBe(false);
    expect(Channel.Probe).toBe(0x10);
  });
  it("不認得的頻道與控制型別：忽略，兩者分得出來", () => {
    expect(parseBinary(buf(unhex("7f 00")))).toBeNull();
    expect(parseBinary(buf(controlMsg(0x010e, unhex("01"))))).toEqual({ kind: "ignored" });
    expect(parseBinary(buf(controlMsg(0x5501, unhex("01 02 03"))))).toEqual({ kind: "ignored" });
  });
  it("控制封包後面多出來的 bytes 不影響解析，宣告長度比實際長就丟掉", () => {
    expect(parseBinary(buf(unhex(VECTORS.rx_end_ok + " 99 99")))).toEqual({ kind: "hostEnd", reason: 0x80030023 });
    expect(parseBinary(buf(unhex("00 09 01 08 00 80 03 00 23")))).toBeNull();
  });
});

describe("截斷的訊息都不丟例外", () => {
  const all: [string, Uint8Array][] = [
    ...Object.entries(VECTORS).map(([k, v]) => [k, unhex(v)] as [string, Uint8Array]),
    ["video", videoMsg(true, 123, unhex("00 00 01 67 64 00 33"))],
    ["audio", audioMsg(unhex("fc 01 02"))],
    ["probe", unhex("10 01 02 03 04")],
    ["hdr", controlMsg(0x010e, unhex("01"))],
  ];
  it.each(all)("%s", (_n, full) => {
    for (let n = 0; n <= full.length; n++) {
      const cut = full.slice(0, n);
      expect(() => parseBinary(cut.buffer as ArrayBuffer), `長度 ${n}`).not.toThrow();
    }
  });
  it("少於標頭或沒有內容的影像、聲音當成無效", () => {
    for (const s of ["01", "01 01", "01 01 00 00 00 00", "02", "00", "00 09 01 04 00", "00 09 01 01 00 02", ""]) {
      expect(parseBinary(buf(unhex(s))), s).toBeNull();
    }
  });
});

describe("text 訊息", () => {
  it("認得的種類原樣回來，欄位型別不對的補成安全的值", () => {
    expect(parseText('{"t":"stage","stage":"gateway"}')).toEqual({ t: "stage", stage: "gateway" });
    expect(parseText('{"t":"rtt","ms":12,"var_ms":3}')).toEqual({ t: "rtt", ms: 12, varMs: 3 });
    expect(parseText('{"t":"error","code":"sun_busy","params":{"user":"amy"},"detail":"x"}'))
      .toEqual({ t: "error", code: "sun_busy", params: { user: "amy" }, detail: "x" });
    expect(parseText('{"t":"error"}')).toEqual({ t: "error", code: "", params: {}, detail: "" });
    expect(parseText('{"t":"ended","reason":"idle","resumable":true}')).toEqual({ t: "ended", reason: "idle", resumable: true });
    expect(parseText('{"t":"notice","code":"sun_idle_soon","params":{"s":60}}'))
      .toEqual({ t: "notice", code: "sun_idle_soon", params: { s: 60 } });
  });
  it("ready 的欄位", () => {
    const r = parseText(JSON.stringify({
      t: "ready", codec: "hevc", width: 1920, height: 1080, fps: 60, bitrate_kbps: 15000,
      audio: { sample_rate: 48000, channels: 2, samples_per_frame: 240 },
      app: "Desktop", end_mode: "keep", keep_seconds: 60,
    }));
    expect(r).toEqual({
      t: "ready", codec: "hevc", width: 1920, height: 1080, fps: 60, bitrateKbps: 15000,
      audio: { sampleRate: 48000, channels: 2, samplesPerFrame: 240 }, app: "Desktop", endMode: "keep", keepSeconds: 60,
    });
    // 沒有聲音資訊、編碼不認得：不丟例外
    expect(parseText('{"t":"ready","codec":"vp9"}')).toBeNull();
    expect(parseText('{"t":"ready","codec":"h264","width":640,"height":480,"fps":30}')).toMatchObject({ audio: null, endMode: "quit" });
  });
  it("不認得的種類、不是 JSON、不是物件：忽略", () => {
    for (const s of ['{"t":"future"}', "{", "[]", "null", '"x"', "{}", '{"t":5}', '{"t":"stage","stage":"zzz"}']) {
      expect(parseText(s), s).toBeNull();
    }
  });
  it("start：自動時不送 prefer；數字都是整數", () => {
    const base = { ticket: "tk", width: 1920, height: 1080, fps: 60, bitrateKbps: 15000.4, codecs: ["h264", "av1"] as const };
    expect(JSON.parse(startMessage({ ...base, codecs: [...base.codecs] }))).toEqual({
      t: "start", ticket: "tk", width: 1920, height: 1080, fps: 60, bitrate_kbps: 15000, codecs: ["h264", "av1"],
    });
    expect(JSON.parse(startMessage({ ...base, codecs: [...base.codecs], prefer: "av1" })).prefer).toBe("av1");
  });
});

describe("欄位範圍", () => {
  it("超出有號 16 位元的值夾在範圍內，不會繞成反方向", () => {
    expect(decodeClient(buildRelMouse(40000, -40000))).toEqual({ t: "rel", dx: 32767, dy: -32768 });
    expect(decodeClient(buildWheel(-1200))).toEqual({ t: "wheel", v: -1200 });
  });
  it("文字超過 32 bytes 或空的不建立訊息", () => {
    expect(() => buildText(new Uint8Array(33))).toThrow(RangeError);
    expect(() => buildText(new Uint8Array(0))).toThrow(RangeError);
    expect(buildText(new Uint8Array(32).fill(65)).length).toBe(13 + 32);
  });
});
