/**
 * KeyboardEvent.code → Windows 虛擬鍵碼（規格附錄 A）。依實體按鍵位置對照美式鍵盤，不看 key。
 * 數字鍵盤依 NumLock 開啟時的意義送出。
 */
const TABLE = new Map<string, number>([
  ["Backspace", 0x08], ["Tab", 0x09], ["Enter", 0x0d], ["NumpadEnter", 0x0d], ["Pause", 0x13], ["CapsLock", 0x14],
  ["KanaMode", 0x15], ["Escape", 0x1b], ["Convert", 0x1c], ["NonConvert", 0x1d], ["Space", 0x20], ["PageUp", 0x21],
  ["PageDown", 0x22], ["End", 0x23], ["Home", 0x24], ["ArrowLeft", 0x25], ["ArrowUp", 0x26], ["ArrowRight", 0x27],
  ["ArrowDown", 0x28], ["PrintScreen", 0x2c], ["Insert", 0x2d], ["Delete", 0x2e], ["MetaLeft", 0x5b],
  ["MetaRight", 0x5c], ["ContextMenu", 0x5d], ["NumpadMultiply", 0x6a], ["NumpadAdd", 0x6b],
  ["NumpadSubtract", 0x6d], ["NumpadDecimal", 0x6e], ["NumpadDivide", 0x6f], ["NumLock", 0x90], ["ScrollLock", 0x91],
  ["ShiftLeft", 0xa0], ["ShiftRight", 0xa1], ["ControlLeft", 0xa2], ["ControlRight", 0xa3], ["AltLeft", 0xa4],
  ["AltRight", 0xa5], ["Semicolon", 0xba], ["Equal", 0xbb], ["Comma", 0xbc], ["Minus", 0xbd], ["Period", 0xbe],
  ["Slash", 0xbf], ["Backquote", 0xc0], ["BracketLeft", 0xdb], ["Backslash", 0xdc], ["BracketRight", 0xdd],
  ["Quote", 0xde], ["IntlBackslash", 0xe2], ["IntlRo", 0xe2],
]);
for (let i = 0; i < 26; i++) TABLE.set(`Key${String.fromCharCode(65 + i)}`, 0x41 + i);
for (let i = 0; i < 10; i++) {
  TABLE.set(`Digit${i}`, 0x30 + i);
  TABLE.set(`Numpad${i}`, 0x60 + i);
}
for (let i = 1; i <= 24; i++) TABLE.set(`F${i}`, 0x6f + i);

/** 表上沒有的回傳 null：不送 */
export function vkFromCode(code: string): number | null {
  return TABLE.get(code) ?? null;
}

/** 不必按 Shift 的符號與空白；字母與數字另外算 */
const PLAIN: Readonly<Record<string, string>> = {
  " ": "Space", "`": "Backquote", "-": "Minus", "=": "Equal", "[": "BracketLeft", "]": "BracketRight", "\\": "Backslash",
  ";": "Semicolon", "'": "Quote", ",": "Comma", ".": "Period", "/": "Slash",
};
const SHIFTED: Readonly<Record<string, string>> = {
  "~": "Backquote", "_": "Minus", "+": "Equal", "{": "BracketLeft", "}": "BracketRight", "|": "Backslash",
  ":": "Semicolon", "\"": "Quote", "<": "Comma", ">": "Period", "?": "Slash",
};
const DIGIT_SHIFTED = ")!@#$%^&*(";

/** 一個字元在美式鍵盤上怎麼打（規格 4.6）；可列印的 ASCII 以外回傳 null */
export function usKey(ch: string): { code: string; shift: boolean } | null {
  if (/^[a-z]$/.test(ch)) return { code: `Key${ch.toUpperCase()}`, shift: false };
  if (/^[A-Z]$/.test(ch)) return { code: `Key${ch}`, shift: true };
  if (/^[0-9]$/.test(ch)) return { code: `Digit${ch}`, shift: false };
  if (ch.length !== 1) return null;
  const d = DIGIT_SHIFTED.indexOf(ch);
  if (d >= 0) return { code: `Digit${d}`, shift: true };
  if (PLAIN[ch]) return { code: PLAIN[ch], shift: false };
  return SHIFTED[ch] ? { code: SHIFTED[ch], shift: true } : null;
}
