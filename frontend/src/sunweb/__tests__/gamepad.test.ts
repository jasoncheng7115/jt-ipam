import { beforeEach, describe, expect, it, vi } from "vitest";
import { GamepadManager, gamepadType, readPad } from "../gamepad";
import { RumbleController, type Actuator } from "../rumble";
import { decodeClient, type ClientMsg, type PadState } from "./wire";

interface MockPad {
  index: number; id: string; mapping: string; connected: boolean;
  axes: number[]; buttons: { pressed: boolean; value: number }[]; vibrationActuator?: unknown;
}
function pad(index = 0, over: Partial<MockPad> = {}): MockPad {
  return {
    index, id: "Xbox Wireless Controller (STANDARD GAMEPAD Vendor: 045e Product: 02ea)", mapping: "standard", connected: true,
    axes: [0, 0, 0, 0], buttons: Array.from({ length: 17 }, () => ({ pressed: false, value: 0 })), ...over,
  };
}
const press = (p: MockPad, i: number, value = 1) => { p.buttons[i] = { pressed: value > 0, value }; };
const G = (p: MockPad) => p as unknown as Gamepad;

describe("4.7 配置對照", () => {
  it.each([
    [0, 0x1000], [1, 0x2000], [2, 0x4000], [3, 0x8000], [4, 0x0100], [5, 0x0200], [8, 0x0020], [9, 0x0010], [10, 0x0040],
    [11, 0x0080], [12, 0x0001], [13, 0x0002], [14, 0x0004], [15, 0x0008], [16, 0x0400],
  ])("瀏覽器按鍵 %i", (i, flag) => {
    const p = pad();
    press(p, i);
    expect(readPad(G(p), false).buttons).toBe(flag);
  });
  it("扳機走自己的欄位，0 到 255", () => {
    const p = pad();
    press(p, 6, 0.5); press(p, 7, 1);
    expect(readPad(G(p), false)).toMatchObject({ buttons: 0, lt: 128, rt: 255 });
  });
  it("y 軸反號、x 不用，範圍限制在 16 位元", () => {
    expect(readPad(G(pad(0, { axes: [1, 1, -1, -1] })), false)).toMatchObject({ lx: 32767, ly: -32768, rx: -32768, ry: 32767 });
    expect(readPad(G(pad(0, { axes: [1.2, -1.2, 0, 0] })), false)).toMatchObject({ lx: 32767, ly: 32767, rx: 0, ry: 0 });
  });
  it("死區 0.05：離中心不到就是 0，其餘原樣", () => {
    expect(readPad(G(pad(0, { axes: [0.03, 0.03, 0.05, 0] })), false)).toMatchObject({ lx: 0, ly: 0, rx: Math.round(0.05 * 32767) });
    expect(readPad(G(pad(0, { axes: [0.04, 0.04, 0, 0] })), false).lx).toBeGreaterThan(0);
  });
  it("對調 A/B 與 X/Y", () => {
    const p = pad();
    press(p, 0); press(p, 3);
    expect(readPad(G(p), true).buttons).toBe(0x2000 | 0x4000);
  });
  it("類型：Chrome 與 Firefox 的 id 寫法", () => {
    expect(gamepadType("Xbox Wireless Controller (STANDARD GAMEPAD Vendor: 045e Product: 02ea)")).toBe(1);
    expect(gamepadType("DualSense (STANDARD GAMEPAD Vendor: 054C Product: 0ce6)")).toBe(2);
    expect(gamepadType("057e-2009-Pro Controller")).toBe(3);
    expect(gamepadType("Generic (Vendor: 1234 Product: 5678)")).toBe(0);
    expect(gamepadType("")).toBe(0);
  });
});

describe("4.7 接上、拔掉與補送", () => {
  let pads: (MockPad | null)[];
  let now: number;
  let sent: ClientMsg[];
  let g: GamepadManager;
  const states = () => sent.filter((m): m is PadState => m.t === "pad");
  beforeEach(() => {
    pads = [null, null, null, null];
    now = 0;
    sent = [];
    g = new GamepadManager({ getGamepads: () => pads.map((p) => p && G(p)), now: () => now });
  });
  const attach = () => g.attach((b) => { sent.push(decodeClient(b)); });

  it("接上：先送接上再送狀態；沒變化不送；每秒補送", () => {
    attach();
    pads[0] = pad(0, { vibrationActuator: { playEffect: vi.fn(), effects: ["dual-rumble", "trigger-rumble"] } });
    g.poll();
    expect(sent).toEqual([
      { t: "arrival", id: 0, type: 1, caps: 7, buttons: 0xf7ff },
      { t: "pad", id: 0, mask: 1, buttons: 0, lt: 0, rt: 0, lx: 0, ly: 0, rx: 0, ry: 0 },
    ]);
    now = 4; g.poll(); now = 999; g.poll();
    expect(sent).toHaveLength(2);
    now = 1000; g.poll();
    expect(sent).toHaveLength(3);
    press(pads[0]!, 0);
    now = 1004; g.poll();
    expect(states()[2].buttons).toBe(0x1000);
  });
  it("沒有震動就不宣告；少按鍵的手把只宣告有的", () => {
    attach();
    pads[1] = pad(1, { id: "054c-0ce6-DualSense", buttons: Array.from({ length: 16 }, () => ({ pressed: false, value: 0 })) });
    g.poll();
    expect(sent[0]).toEqual({ t: "arrival", id: 0, type: 2, caps: 1, buttons: 0xf3ff });
  });
  it("拔掉：送一則去掉旗標、其餘為 0 的狀態；接回同一支沿用編號", () => {
    attach();
    pads[2] = pad(2); pads[3] = pad(3);
    g.poll();
    press(pads[2]!, 1);
    g.poll();
    sent = [];
    pads[2] = null;
    g.poll();
    expect(states()).toEqual([{ t: "pad", id: 0, mask: 2, buttons: 0, lt: 0, rt: 0, lx: 0, ly: 0, rx: 0, ry: 0 }]);
    sent = [];
    pads[0] = pad(0);
    g.poll();
    expect(sent[0]).toMatchObject({ t: "arrival", id: 2 });
    pads[2] = pad(2);
    sent = [];
    g.poll();
    expect(sent[0]).toMatchObject({ t: "arrival", id: 0 });
    expect(states()[0].mask).toBe(0b111);
  });
  it("最多 4 支；空出來的編號可以給新的", () => {
    attach();
    pads = [0, 1, 2, 3, 4].map((i) => pad(i));
    g.poll();
    expect(sent.filter((m) => m.t === "arrival")).toHaveLength(4);
    expect(states()[states().length - 1].mask).toBe(15);
    pads[1] = null;
    sent = [];
    g.poll();
    expect(sent.filter((m) => m.t === "arrival")).toEqual([expect.objectContaining({ id: 1 })]);
  });
  it("離開焦點：每支一則全 0、旗標保留；回來再送實際狀態", () => {
    attach();
    pads[0] = pad(0, { axes: [1, 0, 0, 0] }); pads[1] = pad(1);
    press(pads[0]!, 0);
    g.poll();
    sent = [];
    g.setActive(false);
    expect(states()).toEqual([
      expect.objectContaining({ id: 0, mask: 3, buttons: 0, lx: 0 }), expect.objectContaining({ id: 1, mask: 3, buttons: 0 }),
    ]);
    now += 4; g.poll();
    expect(states()).toHaveLength(2);
    g.setActive(true);
    g.poll();
    expect(states()[2]).toMatchObject({ id: 0, buttons: 0x1000, lx: 32767 });
  });
  it("重連後每一支重新送接上，編號不變；斷線期間不送", () => {
    attach();
    pads[1] = pad(1); g.poll();
    pads[0] = pad(0); g.poll();
    g.detach();
    sent = [];
    press(pads[0]!, 0);
    g.poll();
    expect(sent).toEqual([]);
    attach();
    expect(sent.filter((m) => m.t === "arrival").map((m) => (m as { id: number }).id)).toEqual([0, 1]);
    expect(states().map((s) => [s.id, s.mask, s.buttons])).toEqual([[0, 3, 0], [1, 3, 0x1000]]);
  });
  it("配置不是 standard：不送，列在清單裡讓介面說明", () => {
    attach();
    pads[0] = pad(0, { mapping: "", id: "Weird Pad" });
    g.poll();
    expect(sent).toEqual([]);
    expect(g.list()).toEqual([{ slot: null, index: 0, name: "Weird Pad", standard: false, canRumble: false }]);
  });
  it("清單的名稱去掉廠商代碼；數量改變會通知", () => {
    const changed = vi.fn();
    g = new GamepadManager({ getGamepads: () => pads.map((p) => p && G(p)), now: () => now, changed });
    pads[0] = pad(0);
    g.poll(); g.poll();
    expect(changed).toHaveBeenCalledTimes(1);
    expect(g.list()[0]).toMatchObject({ slot: 0, name: "Xbox Wireless Controller", standard: true });
    pads[0] = null; g.poll();
    expect(changed).toHaveBeenCalledTimes(2);
  });
  it("getGamepads 丟例外（被權限政策擋住）不影響其他功能", () => {
    g = new GamepadManager({ getGamepads: () => { throw new Error("SecurityError"); }, now: () => now });
    expect(() => g.poll()).not.toThrow();
  });
});

describe("4.7 震動", () => {
  let now: number;
  let plays: [string, GamepadEffectParameters | undefined][];
  let resets: number;
  let r: RumbleController;
  const act = (effects?: string[]): Actuator => ({
    effects,
    playEffect: async (t, p) => { plays.push([t, p]); return "complete"; },
    reset: async () => { resets++; return "complete"; },
  });
  beforeEach(() => { now = 0; plays = []; resets = 0; });
  const make = (a: Actuator | null) => { r = new RumbleController((s) => (s === 0 ? a : null), () => now); };

  it("低頻是 strong、高頻是 weak；播完之前重新播放，直到兩個 0 才停", () => {
    make(act(["dual-rumble"]));
    r.dual(0, 65535, 32768);
    expect(plays).toHaveLength(1);
    expect(plays[0][0]).toBe("dual-rumble");
    expect(plays[0][1]).toMatchObject({ strongMagnitude: 1, weakMagnitude: 32768 / 65535 });
    const dur = plays[0][1]!.duration!;
    for (now = 0; now < 3000; now += 50) r.tick();
    expect(plays.length).toBeGreaterThanOrEqual(3);
    expect(3000 / plays.length).toBeLessThan(dur);
    r.dual(0, 0, 0);
    expect(resets).toBe(1);
    const n = plays.length;
    now += 5000; r.tick();
    expect(plays).toHaveLength(n);
  });
  it("10 秒沒有新的指令就停", () => {
    make(act());
    r.dual(0, 1000, 0);
    for (now = 0; now <= 10_000; now += 100) r.tick();
    expect(resets).toBe(1);
    const n = plays.length;
    for (; now < 20_000; now += 100) r.tick();
    expect(plays).toHaveLength(n);
  });
  it("扳機震動：支援才用，並帶著目前的主震動", () => {
    make(act(["dual-rumble", "trigger-rumble"]));
    r.dual(0, 65535, 0);
    r.trigger(0, 65535, 0);
    expect(plays[1]).toEqual(["trigger-rumble", expect.objectContaining({ strongMagnitude: 1, leftTrigger: 1, rightTrigger: 0 })]);
    make(act(["dual-rumble"]));
    plays = [];
    r.trigger(0, 65535, 65535);
    expect(plays).toEqual([]);
  });
  it("沒有震動的手把、不存在的編號：忽略", () => {
    make(null);
    expect(() => { r.dual(0, 1, 1); r.dual(9, 1, 1); r.tick(); r.stopAll(); }).not.toThrow();
  });
  it("關掉震動：馬上停，之後的指令不播；打開之後下一則才有作用", () => {
    make(act());
    r.dual(0, 5, 5);
    r.setEnabled(false);
    expect(resets).toBe(1);
    r.dual(0, 9, 9);
    expect(plays).toHaveLength(1);
    r.setEnabled(true);
    r.dual(0, 9, 9);
    expect(plays).toHaveLength(2);
  });
  it("全部停止：斷線、失去焦點、卸載", () => {
    make(act());
    r.dual(0, 5, 5);
    r.stopAll();
    r.stopAll();
    expect(resets).toBe(1);
  });
});
