/**
 * 測試用的「後端那一側」編解碼（規格第 2、4 節）：照規格的表格另外寫一份，不引用播放器自己的程式，
 * 兩邊才會互相驗證。fakeSunshine.ts 與各測試檔共用。
 */

export function hex(b: ArrayBuffer | ArrayBufferView): string {
  const u = b instanceof ArrayBuffer ? new Uint8Array(b) : new Uint8Array(b.buffer, b.byteOffset, b.byteLength);
  return Array.from(u, (x) => x.toString(16).padStart(2, "0")).join(" ");
}

export function unhex(s: string): Uint8Array {
  const parts = s.trim().split(/\s+/).filter(Boolean);
  const out = new Uint8Array(parts.length);
  parts.forEach((p, i) => { out[i] = parseInt(p, 16); });
  return out;
}

/** 4.2 的測試向量（整則 WebSocket 訊息） */
export const VECTORS = {
  keyframe: "00 02 03 02 00 00 00",
  rel_1_0: "00 06 02 0c 00 00 00 00 08 07 00 00 00 00 01 00 00",
  rel_neg: "00 06 02 0c 00 00 00 00 08 07 00 00 00 ff ff ff fe",
  abs_0_1: "00 06 02 12 00 00 00 00 0e 05 00 00 00 00 00 00 01 00 00 03 e8 03 e8",
  left_down: "00 06 02 09 00 00 00 00 05 08 00 00 00 01",
  left_up: "00 06 02 09 00 00 00 00 05 09 00 00 00 01",
  wheel_up: "00 06 02 0e 00 00 00 00 0a 0a 00 00 00 00 78 00 78 00 00",
  hwheel_10: "00 06 02 0a 00 00 00 00 06 01 00 00 55 00 0a",
  ctrl_a_down: "00 06 02 0e 00 00 00 00 0a 03 00 00 00 00 41 00 02 00 00",
  shift_a_up: "00 06 02 0e 00 00 00 00 0a 04 00 00 00 00 41 00 01 00 00",
  text_hello: "00 06 02 0d 00 00 00 00 09 17 00 00 00 68 65 6c 6c 6f",
  pad_arrival: "00 06 02 10 00 00 00 00 0c 04 00 00 55 01 02 01 00 00 70 00 00",
  pad_state: "00 06 02 22 00 00 00 00 1e 0c 00 00 00 1a 00 00 00 01 00 14 00 00 90 02 03 04 00 05 00 06 00 07 00 "
    + "9c 00 04 00 55 00",
  rx_rumble: "00 0b 01 0a 00 00 00 00 00 01 00 02 00 03 00",
  rx_trigger: "00 00 55 06 00 01 00 02 00 03 00",
  rx_end_ok: "00 09 01 04 00 80 03 00 23",
  rx_end_short: "00 09 01 02 00 00 02",
} as const;

export interface PadState {
  t: "pad"; id: number; mask: number; buttons: number; lt: number; rt: number;
  lx: number; ly: number; rx: number; ry: number;
}

/** 播放器送來的一則訊息，解成看得懂的樣子 */
export type ClientMsg =
  | { t: "probe"; data: Uint8Array }
  | { t: "keyframe" }
  | { t: "key"; down: boolean; vk: number; mods: number }
  | { t: "abs"; x: number; y: number; w: number; h: number }
  | { t: "rel"; dx: number; dy: number }
  | { t: "button"; down: boolean; button: number }
  | { t: "wheel"; v: number }
  | { t: "hwheel"; v: number }
  | { t: "text"; text: string }
  | { t: "arrival"; id: number; type: number; caps: number; buttons: number }
  | PadState;

/** 格式不對就丟例外：假後端跟真的一樣，不接受不允許的內容 */
export function decodeClient(buf: ArrayBuffer | Uint8Array): ClientMsg {
  const u = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
  const v = new DataView(u.buffer, u.byteOffset, u.byteLength);
  if (u[0] === 0x10) return { t: "probe", data: u.slice() };
  if (u[0] !== 0x00) throw new Error(`channel ${u[0]}`);
  const type = v.getUint16(1, true);
  const len = v.getUint16(3, true);
  if (len !== u.length - 5) throw new Error(`control length ${len} != ${u.length - 5}`);
  if (type === 0x0302) {
    if (hex(u.subarray(5)) !== "00 00") throw new Error("keyframe body");
    return { t: "keyframe" };
  }
  if (type !== 0x0206) throw new Error(`control type 0x${type.toString(16)}`);
  if (v.getUint32(5, false) !== u.length - 9) throw new Error("input length");
  const kind = v.getUint32(9, true);
  const at = 13;
  const body = u.length - at;
  const want = (n: number) => { if (body !== n) throw new Error(`kind 0x${kind.toString(16)} body ${body} != ${n}`); };
  switch (kind) {
    case 0x03: case 0x04:
      want(6);
      if (u[at] !== 0 || v.getUint16(at + 4) !== 0) throw new Error("key padding");
      return { t: "key", down: kind === 0x03, vk: v.getUint16(at + 1, true), mods: u[at + 3] };
    case 0x05:
      want(10);
      if (v.getInt16(at + 4) !== 0) throw new Error("abs padding");
      return { t: "abs", x: v.getInt16(at), y: v.getInt16(at + 2), w: v.getInt16(at + 6), h: v.getInt16(at + 8) };
    case 0x07: want(4); return { t: "rel", dx: v.getInt16(at), dy: v.getInt16(at + 2) };
    case 0x08: case 0x09: want(1); return { t: "button", down: kind === 0x08, button: u[at] };
    case 0x0a:
      want(6);
      if (v.getInt16(at) !== v.getInt16(at + 2) || v.getInt16(at + 4) !== 0) throw new Error("wheel body");
      return { t: "wheel", v: v.getInt16(at) };
    case 0x55000001: want(2); return { t: "hwheel", v: v.getInt16(at) };
    case 0x17:
      if (body < 1 || body > 32) throw new Error(`text ${body} bytes`);
      return { t: "text", text: new TextDecoder("utf-8", { fatal: true }).decode(u.subarray(at)) };
    case 0x55000004:
      want(8);
      return { t: "arrival", id: u[at], type: u[at + 1], caps: v.getUint16(at + 2, true), buttons: v.getUint32(at + 4, true) };
    case 0x0c:
      want(26);
      if (v.getUint16(at, true) !== 0x1a || v.getUint16(at + 6, true) !== 0x14
          || v.getUint16(at + 20, true) !== 0x9c || v.getUint16(at + 24, true) !== 0x55) throw new Error("pad constants");
      return {
        t: "pad", id: v.getUint16(at + 2, true), mask: v.getUint16(at + 4, true),
        buttons: (v.getUint16(at + 8, true) | (v.getUint16(at + 22, true) << 16)) >>> 0,
        lt: u[at + 10], rt: u[at + 11],
        lx: v.getInt16(at + 12, true), ly: v.getInt16(at + 14, true),
        rx: v.getInt16(at + 16, true), ry: v.getInt16(at + 18, true),
      };
    default: throw new Error(`input kind 0x${kind.toString(16)}`);
  }
}

// ── 後端 → 播放器 ──

export function videoMsg(key: boolean, ts: number, data: Uint8Array): Uint8Array {
  const out = new Uint8Array(6 + data.length);
  out[0] = 1;
  out[1] = key ? 1 : 0;
  new DataView(out.buffer).setUint32(2, ts >>> 0, false);
  out.set(data, 6);
  return out;
}

export function audioMsg(data: Uint8Array): Uint8Array {
  const out = new Uint8Array(1 + data.length);
  out[0] = 2;
  out.set(data, 1);
  return out;
}

export function controlMsg(type: number, body: Uint8Array): Uint8Array {
  const out = new Uint8Array(5 + body.length);
  const v = new DataView(out.buffer);
  v.setUint16(1, type, true);
  v.setUint16(3, body.length, true);
  out.set(body, 5);
  return out;
}

export function rumbleMsg(id: number, low: number, high: number): Uint8Array {
  const b = new Uint8Array(10);
  const v = new DataView(b.buffer);
  v.setUint16(4, id, true);
  v.setUint16(6, low, true);
  v.setUint16(8, high, true);
  return controlMsg(0x010b, b);
}

export function triggerMsg(id: number, left: number, right: number): Uint8Array {
  const b = new Uint8Array(6);
  const v = new DataView(b.buffer);
  v.setUint16(0, id, true);
  v.setUint16(2, left, true);
  v.setUint16(4, right, true);
  return controlMsg(0x5500, b);
}

export function hostEndMsg(code: number): Uint8Array {
  const b = new Uint8Array(4);
  new DataView(b.buffer).setUint32(0, code >>> 0, false);
  return controlMsg(0x0109, b);
}
