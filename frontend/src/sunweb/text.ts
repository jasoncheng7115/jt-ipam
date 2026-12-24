/**
 * 傳送文字（規格 4.6）。兩種送法：文字訊息（以 Unicode 字元為單位切成每則不超過 32 bytes 的 UTF-8，每則間隔 5 ms），
 * 或把 ASCII 換成按鍵。不論正常結束、取消或斷線，都不可以留下按著的鍵。
 * 換行改送 Enter、Tab 改送 Tab 鍵；其他控制字元不送。內容不可以寫進 console 或任何儲存空間。
 */
import type { KeyboardState } from "./keyboard";
import { usKey } from "./keymap";
import { buildText, MAX_TEXT_BYTES } from "./protocol";

export const TEXT_MAX_CHARS = 10_000;
const GAP_MS = 5;

export type TextPart =
  | { t: "text"; data: Uint8Array; chars: number }
  | { t: "key"; code: "Enter" | "Tab"; chars: 1 };

function chars(text: string): string[] {
  return Array.from(text.replace(/\r\n?/g, "\n"));
}

/** 以 Unicode 字元計；CRLF 算一個 */
export function textLength(text: string): number {
  return chars(text).length;
}

function isControl(ch: string): boolean {
  const c = ch.codePointAt(0)!;
  return c < 0x20 || c === 0x7f;
}

export function splitText(text: string): TextPart[] {
  const out: TextPart[] = [];
  const enc = new TextEncoder();
  let buf: number[] = [];
  let n = 0;
  const flush = () => {
    if (n) out.push({ t: "text", data: Uint8Array.from(buf), chars: n });
    buf = [];
    n = 0;
  };
  for (const ch of chars(text)) {
    if (ch === "\n" || ch === "\t") {
      flush();
      out.push({ t: "key", code: ch === "\n" ? "Enter" : "Tab", chars: 1 });
      continue;
    }
    if (isControl(ch)) continue;
    const b = enc.encode(ch);
    if (buf.length + b.length > MAX_TEXT_BYTES) flush();
    buf.push(...b);
    n++;
  }
  flush();
  return out;
}

/** 送法：unicode 適合 Windows；Linux 收到 Unicode 是模擬一長串組合鍵，會漏字，改用按鍵 */
export type SendTextMode = "unicode" | "keys";

export interface SendTextOptions {
  /** 回傳 false 表示連線不能送了 */
  send(bytes: Uint8Array): boolean;
  /** 還是開始時的那條連線，而且可以輸入。斷線又重連之後不可以接著打 */
  connected(): boolean;
  keyboard: KeyboardState;
  signal?: AbortSignal;
  /** 已經送出的字元數 */
  progress?(sent: number): void;
}

export type SendTextResult = "done" | "cancelled" | "disconnected" | "too_long";
type Stop = "cancelled" | "disconnected" | null;

export async function sendText(text: string, mode: SendTextMode, o: SendTextOptions): Promise<SendTextResult> {
  if (textLength(text) > TEXT_MAX_CHARS) return "too_long";
  o.keyboard.releaseAll();
  return mode === "keys" ? sendAsKeys(text, o) : sendAsUnicode(text, o);
}

function stopped(o: SendTextOptions): Stop {
  if (o.signal?.aborted) return "cancelled";
  return o.connected() ? null : "disconnected";
}

async function sendAsUnicode(text: string, o: SendTextOptions): Promise<SendTextResult> {
  let sent = 0;
  let first = true;
  for (const p of splitText(text)) {
    if (!first) await wait(GAP_MS);
    first = false;
    const stop = stopped(o);
    if (stop) return stop;
    if (p.t === "text") {
      if (!o.send(buildText(p.data))) return "disconnected";
    } else {
      o.keyboard.press(p.code);
      await wait(GAP_MS);
      o.keyboard.release(p.code);      // 取消也要先放開
    }
    sent += p.chars;
    o.progress?.(sent);
  }
  return "done";
}

const SHIFT = "ShiftLeft";
const KEY_GAP_MS = 4;
/** 文字訊息與按鍵在主機上走不同的路，前後隔開才不會交錯 */
const TEXT_GAP_MS = 30;

/** 可列印的 ASCII 依美式鍵盤換成按鍵，其他一個字元一則。按鍵的狀態一律問 keyboard：切換視窗時可能被全部放開 */
async function sendAsKeys(text: string, o: SendTextOptions): Promise<SendTextResult> {
  const kb = o.keyboard;
  /** 等一下，回傳要不要停 */
  const pause = async (ms: number): Promise<Stop> => { await wait(ms); return stopped(o); };
  let stop = stopped(o);
  if (stop) return stop;
  let sent = 0;
  try {
    for (const ch of chars(text)) {
      const key = ch === "\n" ? { code: "Enter", shift: false } : ch === "\t" ? { code: "Tab", shift: false } : usKey(ch);
      if (key) {
        while (kb.isDown(SHIFT) !== key.shift) {
          if (key.shift) kb.press(SHIFT);
          else kb.release(SHIFT);
          if ((stop = await pause(KEY_GAP_MS))) return stop;
        }
        kb.press(key.code);
        stop = await pause(KEY_GAP_MS);
        kb.release(key.code);          // 取消也要先放開
      } else {
        if (isControl(ch)) continue;
        kb.release(SHIFT);
        if ((stop = await pause(TEXT_GAP_MS))) return stop;
        if (!o.send(buildText(new TextEncoder().encode(ch)))) return "disconnected";
      }
      o.progress?.(++sent);
      if (stop || (stop = await pause(key ? KEY_GAP_MS : TEXT_GAP_MS))) return stop;
    }
    return "done";
  } finally {
    kb.release(SHIFT);
  }
}

function wait(ms: number): Promise<void> {
  return new Promise((r) => { setTimeout(r, ms); });
}
