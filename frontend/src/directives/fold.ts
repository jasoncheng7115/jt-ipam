/**
 * 點卡片的標題列收合或展開：`<n-card v-fold="'racks.floor'">`，記在瀏覽器（每張卡片一個名稱）。
 *
 * 用屬性而不是 class：naive-ui 重畫時會整個換掉 class。標題列裡的按鈕、輸入框照樣是自己的動作。
 */
import type { Directive } from "vue";

const KEY = "jt.fold.";
const header = (el: HTMLElement) => el.querySelector<HTMLElement>(":scope > .n-card-header");
const read = (name: string) => { try { return localStorage.getItem(KEY + name) === "1"; } catch { return false; } };

function apply(el: HTMLElement, closed: boolean) {
  el.dataset.fold = closed ? "closed" : "open";
  const h = header(el);
  if (!h) return;
  h.tabIndex = 0; h.setAttribute("role", "button"); h.setAttribute("aria-expanded", String(!closed));
}
function toggle(el: HTMLElement) {
  const closed = el.dataset.fold !== "closed";
  apply(el, closed);
  const name = el.dataset.foldName;
  try { if (name && closed) localStorage.setItem(KEY + name, "1"); else if (name) localStorage.removeItem(KEY + name); } catch { /* 隱私模式不記 */ }
}

export const vFold: Directive<HTMLElement, string | undefined> = {
  mounted(el, { value }) {
    if (!value) return;
    el.dataset.foldName = value;
    apply(el, read(value));
    el.addEventListener("click", (ev) => {
      const at = ev.target as HTMLElement, h = header(el);
      if (!h?.contains(at) || at.closest("button, a, input, textarea, .n-base-selection, .n-switch")) return;
      if (window.getSelection()?.toString()) return;                        // 在選標題的文字
      toggle(el);
    });
    el.addEventListener("keydown", (ev) => { if (ev.target === header(el) && (ev.key === "Enter" || ev.key === " ")) { ev.preventDefault(); toggle(el); } });
  },
  updated(el, { value }) { if (value && !header(el)?.hasAttribute("aria-expanded")) apply(el, el.dataset.fold === "closed"); },
};

export function installFoldStyle() {
  if (document.getElementById("jt-fold-style")) return;
  const s = document.createElement("style");
  s.id = "jt-fold-style";
  s.textContent = `
[data-fold] > .n-card-header { cursor: pointer; user-select: none; }
[data-fold] > .n-card-header::after { content: ""; flex: none; width: 9px; height: 9px; margin: 0 6px 4px 12px; align-self: center; border: solid currentColor; border-width: 0 2px 2px 0; opacity: .5; transform: rotate(45deg); transition: transform .15s; }
[data-fold] > .n-card-header:hover::after { opacity: .9; }
[data-fold="closed"] > .n-card-header::after { margin-bottom: 0; transform: rotate(-45deg); }
[data-fold="closed"] > :not(.n-card-header) { display: none !important; }
[data-fold] > .n-card-header:focus-visible { outline: 2px solid #18a058; outline-offset: -3px; }`;
  document.head.appendChild(s);
}
