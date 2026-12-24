import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { KeyboardState } from "../keyboard";
import { usKey, vkFromCode } from "../keymap";
import { sendText, splitText, TEXT_MAX_CHARS, textLength } from "../text";
import { decodeClient } from "./wire";

const parts = (s: string) => splitText(s).map((p) => (p.t === "text" ? new TextDecoder("utf-8", { fatal: true }).decode(p.data) : `<${p.code}>`));

describe("4.6 切段", () => {
  it("剛好 32 bytes 是一段，33 就是兩段", () => {
    expect(parts("a".repeat(32))).toEqual(["a".repeat(32)]);
    expect(parts("a".repeat(33))).toEqual(["a".repeat(32), "a"]);
  });
  it("中文 3 bytes：一段 10 個字，不切在字元中間", () => {
    const s = "中文測試字串共十二個字喔";
    expect(parts(s)).toEqual(["中文測試字串共十二個", "字喔"]);
    for (const p of splitText(s)) expect(p.t === "text" && p.data.length).toBeLessThanOrEqual(32);
  });
  it("表情符號（代理對）不拆開", () => {
    expect(parts("a".repeat(30) + "😀b")).toEqual(["a".repeat(30), "😀b"]);
  });
  it("換行送 Enter、Tab 送 Tab 鍵；CRLF 與 CR 都是一個換行；其他控制字元不送", () => {
    expect(parts("a\nb\tc")).toEqual(["a", "<Enter>", "b", "<Tab>", "c"]);
    expect(parts("a\r\nb\rc")).toEqual(["a", "<Enter>", "b", "<Enter>", "c"]);
    expect(parts("a\u0000\u001b\u007fb")).toEqual(["ab"]);
    expect(parts("")).toEqual([]);
  });
  it("字數以 Unicode 字元計", () => {
    expect(textLength("a😀中\r\n")).toBe(4);
    expect(TEXT_MAX_CHARS).toBe(10_000);
  });
});

describe("4.6 傳送", () => {
  let sent: string[];
  let at: number[];
  let kb: KeyboardState;
  let t0: number;
  let up: boolean;
  const o = () => ({ send, keyboard: kb, connected: () => up });
  const send = (b: Uint8Array): boolean => {
    const m = decodeClient(b);
    sent.push(m.t === "text" ? m.text : m.t === "key" ? `${m.down ? "+" : "-"}${m.vk.toString(16)}/${m.mods}` : m.t);
    at.push(Date.now() - t0);
    return true;
  };
  beforeEach(() => { vi.useFakeTimers(); up = true; sent = []; at = []; t0 = Date.now(); kb = new KeyboardState(send, false); });
  afterEach(() => vi.useRealTimers());

  it("每則間隔 5 ms、回報進度，Enter 有按下與放開", async () => {
    const prog: number[] = [];
    const p = sendText("ab\nc", "unicode", { ...o(), progress: (n) => { prog.push(n); } });
    await vi.advanceTimersByTimeAsync(100);
    expect(await p).toBe("done");
    expect(sent).toEqual(["ab", "+d/0", "-d/0", "c"]);
    expect(at).toEqual([0, 5, 10, 15]);
    expect(prog).toEqual([2, 3, 4]);
  });
  it("先放開按著的鍵", async () => {
    kb.down({ code: "ControlLeft", repeat: false, isComposing: false, keyCode: 17 });
    const p = sendText("x", "unicode", o());
    await vi.advanceTimersByTimeAsync(10);
    await p;
    expect(sent).toEqual(["+a2/2", "-a2/0", "x"]);
  });
  it("取消：停在目前的地方，不會有按著沒放的 Enter", async () => {
    const ac = new AbortController();
    const p = sendText("a\n".repeat(50), "unicode", { ...o(), signal: ac.signal });
    await vi.advanceTimersByTimeAsync(6);
    ac.abort();
    await vi.advanceTimersByTimeAsync(100);
    expect(await p).toBe("cancelled");
    expect(sent.filter((s) => s.startsWith("+")).length).toBe(sent.filter((s) => s.startsWith("-")).length);
    expect(sent.length).toBeLessThan(6);
  });
  it("連線不在了就停；太長直接拒絕", async () => {
    let ok = 1;
    const p = sendText("a".repeat(100), "unicode", { ...o(), send: () => ok-- > 0 });
    await vi.advanceTimersByTimeAsync(100);
    expect(await p).toBe("disconnected");
    expect(await sendText("a".repeat(10_001), "unicode", o())).toBe("too_long");
    expect(sent).toEqual([]);
  });
  it("只有按鍵的內容，斷線時也會停，不會接到下一條連線", async () => {
    for (const mode of ["unicode", "keys"] as const) {
      sent = []; up = true;
      const p = sendText("\n".repeat(20), mode, o());
      await vi.advanceTimersByTimeAsync(1);
      up = false;
      kb.clear();
      const n = sent.length;
      up = false;
      await vi.advanceTimersByTimeAsync(500);
      expect(await p).toBe("disconnected");
      expect(sent.length).toBe(n);
    }
  });

  describe("按鍵送法", () => {
    const run = async (text: string, extra = {}) => {
      const p = sendText(text, "keys", { ...o(), ...extra });
      await vi.advanceTimersByTimeAsync(5000);
      return p;
    };
    it("每個動作間隔 4 ms，連續大寫一直按著 Shift，不需要時先放開，修飾鍵欄位跟著變", async () => {
      expect(await run("aBC1")).toBe("done");
      expect(sent).toEqual(["+41/0", "-41/0", "+a0/1", "+42/1", "-42/1", "+43/1", "-43/1", "-a0/0", "+31/0", "-31/0"]);
      expect(at).toEqual([0, 4, 8, 12, 16, 20, 24, 28, 32, 36]);
    });
    it("空白、換行、Tab 不帶 Shift；以大寫結尾也會放開 Shift", async () => {
      await run("A \r\n\tB");
      expect(sent).toEqual(["+a0/1", "+41/1", "-41/1", "-a0/0", "+20/0", "-20/0", "+d/0", "-d/0", "+9/0", "-9/0",
        "+a0/1", "+42/1", "-42/1", "-a0/0"]);
    });
    it("其他字元一字一則，前後各等 30 ms，之前先放開 Shift；控制字元不送", async () => {
      const prog: number[] = [];
      expect(await run("A中😀\u001bb", { progress: (n: number) => { prog.push(n); } })).toBe("done");
      expect(sent).toEqual(["+a0/1", "+41/1", "-41/1", "-a0/0", "中", "😀", "+42/0", "-42/0"]);
      expect(at).toEqual([0, 4, 8, 12, 42, 102, 132, 136]);
      expect(prog).toEqual([1, 2, 3, 4]);
    });
    it("美式鍵盤對照：0x20 到 0x7e 全部都有，而且照表打回來是同一個字", () => {
      const plain = "`1234567890-=[]\\;',./ ";
      const shifted = "~!@#$%^&*()_+{}|:\"<>? ";
      const vk = [0xc0, 0x31, 0x32, 0x33, 0x34, 0x35, 0x36, 0x37, 0x38, 0x39, 0x30, 0xbd, 0xbb, 0xdb, 0xdd, 0xdc, 0xba, 0xde, 0xbc, 0xbe, 0xbf, 0x20];
      for (let i = 0; i < vk.length; i++) {
        expect([vkFromCode(usKey(plain[i])!.code), usKey(plain[i])!.shift]).toEqual([vk[i], false]);
        if (shifted[i] !== " ") expect([vkFromCode(usKey(shifted[i])!.code), usKey(shifted[i])!.shift]).toEqual([vk[i], true]);
      }
      for (let c = 0x20; c < 0x7f; c++) expect(usKey(String.fromCharCode(c)), String.fromCharCode(c)).not.toBeNull();
      expect(usKey("中")).toBeNull();
      expect(usKey("\u007f")).toBeNull();
      expect(usKey("é")).toBeNull();
    });
    it("在任何時刻取消，都不會留下按著的鍵", async () => {
      for (let ms = 0; ms < 60; ms++) {
        sent = [];
        const ac = new AbortController();
        const p = sendText("AB中c", "keys", { ...o(), signal: ac.signal });
        await vi.advanceTimersByTimeAsync(ms);
        ac.abort();
        await vi.advanceTimersByTimeAsync(200);
        expect(await p).toBe("cancelled");
        const held = new Set<string>();
        for (const s of sent) {
          if (s[0] === "+") held.add(s.slice(1).split("/")[0]);
          if (s[0] === "-") held.delete(s.slice(1).split("/")[0]);
        }
        expect([...held], `${ms} ms`).toEqual([]);
      }
    });
    it("中途被全部放開（切換視窗）：下一個字會重新按 Shift", async () => {
      const p = sendText("AB", "keys", o());
      await vi.advanceTimersByTimeAsync(9);
      kb.releaseAll();
      await vi.advanceTimersByTimeAsync(200);
      expect(await p).toBe("done");
      expect(sent).toEqual(["+a0/1", "+41/1", "-41/1", "-a0/0", "+a0/1", "+42/1", "-42/1", "-a0/0"]);
    });
  });
});
