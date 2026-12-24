/**
 * 鍵盤（規格 4.3）：記住目前按著哪些鍵，決定送什麼、什麼時候全部放開。DOM 事件的綁定在 input.ts。
 *
 * - 主機自己會做重複輸入，所以 repeat 不送；按著的再按、沒按著的放開都不送
 * - 修飾鍵旗標由「按著的鍵」推出來，不用事件上的 ctrlKey 等欄位：那是本機的狀態，全部放開之後兩邊會不一致
 * - 按鍵內容不可以寫進 console 或任何儲存空間
 */
import { vkFromCode } from "./keymap";
import { buildKey, Mod } from "./protocol";

/** KeyboardEvent 裡用得到的欄位 */
export interface KeyLike { code: string; repeat: boolean; isComposing: boolean; keyCode: number }

const MOD_OF: Readonly<Record<string, number>> = {
  ShiftLeft: Mod.Shift, ShiftRight: Mod.Shift, ControlLeft: Mod.Ctrl, ControlRight: Mod.Ctrl,
  AltLeft: Mod.Alt, AltRight: Mod.Alt, MetaLeft: Mod.Meta, MetaRight: Mod.Meta,
};
const isMod = (code: string): boolean => Object.prototype.hasOwnProperty.call(MOD_OF, code);
const isMeta = (code: string): boolean => code === "MetaLeft" || code === "MetaRight";

export class KeyboardState {
  /** 按下的順序；全部放開時反過來放 */
  private readonly pressed = new Set<string>();

  constructor(
    private readonly send: (bytes: Uint8Array) => void,
    private readonly mac: boolean,
  ) {}

  /** 回傳 true 表示這個鍵歸主機管，呼叫端要 preventDefault */
  down(e: KeyLike): boolean {
    if (e.isComposing || e.keyCode === 229 || vkFromCode(e.code) === null) return false;
    if (e.repeat) return true;
    if (this.pressed.has(e.code)) {
      // macOS 按著 Meta 時收不到其他鍵的放開：同一個鍵又按了一次，就補上中間那次放開（例如連按兩次 Cmd+V）
      if (!this.mac || isMod(e.code) || !this.metaDown()) return true;
      this.release(e.code);
    }
    this.press(e.code);
    return true;
  }

  up(e: KeyLike): boolean {
    if (vkFromCode(e.code) === null) return false;
    // 組字中的放開也要處理：組字之前按下的鍵不能留在主機上
    const had = this.release(e.code);
    if (had && this.mac && isMeta(e.code)) {
      for (const c of [...this.pressed].reverse()) if (!isMod(c)) this.release(c);
    }
    return had || !e.isComposing;
  }

  press(code: string): void {
    const vk = vkFromCode(code);
    if (vk === null || this.pressed.has(code)) return;
    this.pressed.add(code);
    this.send(buildKey(vk, true, this.mods()));
  }

  isDown(code: string): boolean { return this.pressed.has(code); }

  /** 原本有按著才送；回傳有沒有送 */
  release(code: string): boolean {
    if (!this.pressed.delete(code)) return false;
    this.send(buildKey(vkFromCode(code)!, false, this.mods()));
    return true;
  }

  /** 4.3：失去焦點、中斷之前等時機。一般鍵先放、修飾鍵後放，免得主機看到單獨的修飾鍵點按 */
  releaseAll(): void {
    const all = [...this.pressed].reverse();
    for (const c of all) if (!isMod(c)) this.release(c);
    for (const c of all) if (isMod(c)) this.release(c);
  }

  /** 連線已經沒了：只忘掉，不送 */
  clear(): void { this.pressed.clear(); }

  private metaDown(): boolean {
    return this.pressed.has("MetaLeft") || this.pressed.has("MetaRight");
  }

  private mods(): number {
    let m = 0;
    for (const c of this.pressed) m |= MOD_OF[c] ?? 0;
    return m;
  }
}

/** 6.2 工具列的特殊按鍵：瀏覽器或作業系統會攔走的組合 */
export const SPECIAL_KEYS = {
  win: ["MetaLeft"],
  altTab: ["AltLeft", "Tab"],
  altF4: ["AltLeft", "F4"],
  esc: ["Escape"],
  taskManager: ["ControlLeft", "ShiftLeft", "Escape"],
} as const satisfies Record<string, readonly string[]>;
export type SpecialKey = keyof typeof SPECIAL_KEYS;

const COMBO_GAP_MS = 20;

/** 6.2：依序按下、間隔 20 ms、反序放開 */
export async function pressCombo(kb: KeyboardState, codes: readonly string[]): Promise<void> {
  const wait = () => new Promise<void>((r) => { setTimeout(r, COMBO_GAP_MS); });
  for (const c of codes) { kb.press(c); await wait(); }
  const back = [...codes].reverse();
  for (let i = 0; i < back.length; i++) {
    if (i > 0) await wait();
    kb.release(back[i]);
  }
}
