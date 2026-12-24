import { beforeEach, describe, expect, it, vi } from "vitest";
import { KeyboardState, pressCombo, SPECIAL_KEYS, type KeyLike } from "../keyboard";
import { vkFromCode } from "../keymap";
import { decodeClient } from "./wire";

describe("附錄 A：code → 按鍵碼", () => {
  it.each([
    ["KeyA", 0x41], ["KeyZ", 0x5a], ["Digit0", 0x30], ["Digit9", 0x39], ["F1", 0x70], ["F12", 0x7b], ["F24", 0x87],
    ["Backspace", 0x08], ["Tab", 0x09], ["Enter", 0x0d], ["NumpadEnter", 0x0d], ["Pause", 0x13], ["CapsLock", 0x14],
    ["Escape", 0x1b], ["Space", 0x20], ["PageUp", 0x21], ["PageDown", 0x22], ["End", 0x23], ["Home", 0x24],
    ["ArrowLeft", 0x25], ["ArrowUp", 0x26], ["ArrowRight", 0x27], ["ArrowDown", 0x28], ["PrintScreen", 0x2c],
    ["Insert", 0x2d], ["Delete", 0x2e], ["MetaLeft", 0x5b], ["MetaRight", 0x5c], ["ContextMenu", 0x5d],
    ["Numpad0", 0x60], ["Numpad9", 0x69], ["NumpadMultiply", 0x6a], ["NumpadAdd", 0x6b], ["NumpadSubtract", 0x6d],
    ["NumpadDecimal", 0x6e], ["NumpadDivide", 0x6f], ["NumLock", 0x90], ["ScrollLock", 0x91], ["ShiftLeft", 0xa0],
    ["ShiftRight", 0xa1], ["ControlLeft", 0xa2], ["ControlRight", 0xa3], ["AltLeft", 0xa4], ["AltRight", 0xa5],
    ["Semicolon", 0xba], ["Equal", 0xbb], ["Comma", 0xbc], ["Minus", 0xbd], ["Period", 0xbe], ["Slash", 0xbf],
    ["Backquote", 0xc0], ["BracketLeft", 0xdb], ["Backslash", 0xdc], ["BracketRight", 0xdd], ["Quote", 0xde],
    ["IntlBackslash", 0xe2], ["IntlRo", 0xe2], ["KanaMode", 0x15], ["Convert", 0x1c], ["NonConvert", 0x1d],
  ])("%s", (code, vk) => { expect(vkFromCode(code)).toBe(vk); });
  it("表上沒有的不送", () => {
    for (const c of ["", "Unidentified", "F25", "AudioVolumeUp", "KeyAA", "toString", "constructor"]) {
      expect(vkFromCode(c), c).toBeNull();
    }
  });
});

describe("4.3 鍵盤", () => {
  let sent: string[];
  const make = (mac = false) => new KeyboardState((b) => {
    const m = decodeClient(b);
    if (m.t !== "key") throw new Error(m.t);
    sent.push(`${m.down ? "+" : "-"}${m.vk.toString(16)}/${m.mods}`);
  }, mac);
  const ev = (code: string, extra: Partial<KeyLike> = {}): KeyLike =>
    ({ code, repeat: false, isComposing: false, keyCode: 0, ...extra });
  beforeEach(() => { sent = []; });

  it("修飾鍵的旗標是事件發生之後的狀態", () => {
    const k = make();
    k.down(ev("ControlLeft")); k.down(ev("KeyC")); k.up(ev("KeyC")); k.up(ev("ControlLeft"));
    expect(sent).toEqual(["+a2/2", "+43/2", "-43/2", "-a2/0"]);
  });
  it("左右兩個 Shift：放開一個還有另一個", () => {
    const k = make();
    k.down(ev("ShiftLeft")); k.down(ev("ShiftRight")); k.up(ev("ShiftLeft")); k.down(ev("KeyA")); k.up(ev("ShiftRight"));
    expect(sent).toEqual(["+a0/1", "+a1/1", "-a0/1", "+41/1", "-a1/0"]);
  });
  it("Alt 與 Meta 的旗標", () => {
    const k = make();
    k.down(ev("AltLeft")); k.down(ev("MetaRight")); k.down(ev("AltRight"));
    expect(sent).toEqual(["+a4/4", "+5c/12", "+a5/12"]);
  });
  it("重複事件不送但要攔下；已經按著的再按、沒按著的放開都不送", () => {
    const k = make();
    expect(k.down(ev("KeyA"))).toBe(true);
    expect(k.down(ev("KeyA", { repeat: true }))).toBe(true);
    k.down(ev("KeyA"));
    k.up(ev("KeyB"));
    k.up(ev("KeyA")); k.up(ev("KeyA"));
    expect(sent).toEqual(["+41/0", "-41/0"]);
  });
  it("表上沒有的 code：不送也不攔", () => {
    const k = make();
    expect(k.down(ev("AudioVolumeUp"))).toBe(false);
    expect(k.up(ev("AudioVolumeUp"))).toBe(false);
    expect(sent).toEqual([]);
  });
  it("輸入法組字中不送、不攔；組字前按著的鍵照樣放開", () => {
    const k = make();
    k.down(ev("ShiftLeft"));
    expect(k.down(ev("KeyJ", { isComposing: true }))).toBe(false);
    expect(k.down(ev("KeyK", { keyCode: 229 }))).toBe(false);
    k.up(ev("KeyJ", { isComposing: true }));
    k.up(ev("ShiftLeft", { isComposing: true }));
    expect(sent).toEqual(["+a0/1", "-a0/0"]);
  });
  it("全部放開：非修飾鍵先放，旗標跟著遞減，之後的放開事件不重複送", () => {
    const k = make();
    k.down(ev("ControlLeft")); k.down(ev("AltLeft")); k.down(ev("KeyA")); k.down(ev("KeyB"));
    sent = [];
    k.releaseAll();
    expect(sent).toEqual(["-42/6", "-41/6", "-a4/2", "-a2/0"]);
    sent = [];
    k.releaseAll();
    k.up(ev("KeyA"));
    expect(sent).toEqual([]);
  });
  it("clear() 只清狀態，不送（連線已經沒了）", () => {
    const k = make();
    k.down(ev("ControlLeft"));
    sent = [];
    k.clear();
    k.down(ev("KeyA"));
    expect(sent).toEqual(["+41/0"]);
  });
  it("macOS：Meta 放開時其餘非修飾鍵全部放開，修飾鍵留著", () => {
    const k = make(true);
    k.down(ev("MetaLeft")); k.down(ev("ShiftLeft")); k.down(ev("KeyC")); k.down(ev("KeyV"));
    sent = [];
    k.up(ev("MetaLeft"));
    expect(sent).toEqual(["-5b/1", "-56/1", "-43/1"]);
  });
  it("macOS：Meta 按著時同一個鍵再按一次（沒有放開事件）要能再觸發", () => {
    const k = make(true);
    k.down(ev("MetaLeft")); k.down(ev("KeyV")); k.down(ev("KeyV"));
    expect(sent).toEqual(["+5b/8", "+56/8", "-56/8", "+56/8"]);
  });
  it("其他系統的 Meta 放開不動別的鍵", () => {
    const k = make();
    k.down(ev("MetaLeft")); k.down(ev("KeyR"));
    sent = [];
    k.up(ev("MetaLeft"));
    expect(sent).toEqual(["-5b/0"]);
  });
  it("特殊按鍵：依序按下、間隔 20 ms、反序放開", async () => {
    vi.useFakeTimers();
    try {
      const k = make();
      const at: number[] = [];
      const t0 = Date.now();
      const spy = vi.spyOn(sent, "push").mockImplementation((s: string) => { at.push(Date.now() - t0); sent[sent.length] = s; return 0; });
      const done = pressCombo(k, SPECIAL_KEYS.taskManager);
      await vi.advanceTimersByTimeAsync(200);
      await done;
      spy.mockRestore();
      expect(sent).toEqual(["+a2/2", "+a0/3", "+1b/3", "-1b/3", "-a0/2", "-a2/0"]);
      expect(at).toEqual([0, 20, 40, 60, 80, 100]);
      expect(Object.keys(SPECIAL_KEYS)).toEqual(["win", "altTab", "altF4", "esc", "taskManager"]);
    } finally { vi.useRealTimers(); }
  });
});
