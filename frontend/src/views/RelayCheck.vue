<script setup lang="ts">
/**
 * 轉送節點的測試頁：由管理頁放在看不見的 iframe 裡（/relay-check/<節點>）。
 * 後端送出這一頁時，CSP 只准連這一個節點，所以節點還沒啟用也測得到。只跟同源的上層頁面講話。
 */
import { onBeforeUnmount, onMounted } from "vue";
import { watchCsp } from "@/utils/relayWs";

let ws: WebSocket | null = null;
let unwatch: (() => void) | null = null;

function report(result: Record<string, unknown>) {
  window.parent.postMessage({ source: "relay-check", ...result }, location.origin);
}
function onMessage(ev: MessageEvent) {
  if (ev.origin !== location.origin || ev.source !== window.parent || ev.data?.source !== "relay-admin" || ws) return;
  const { url, ticket } = ev.data as { url: string; ticket: string };
  let done = false;
  const finish = (r: Record<string, unknown>) => { if (!done) { done = true; report(r); ws?.close(); } };
  unwatch = watchCsp(url, () => finish({ state: "blocked" }));
  try {
    ws = new WebSocket(url);
  } catch { finish({ state: "blocked" }); return; }
  ws.onopen = () => ws?.send(JSON.stringify({ ticket }));
  ws.onmessage = (m) => {
    try {
      const p = JSON.parse(m.data);
      finish(p.type === "answer" ? { state: "ok", answer: p.answer } : { state: "refused", error: p });
    } catch { finish({ state: "unreachable" }); }
  };
  // 被 CSP 擋下時，擋下的事件比 error 晚一點到
  ws.onerror = () => setTimeout(() => finish({ state: "unreachable" }), 200);
  ws.onclose = () => setTimeout(() => finish({ state: "unreachable" }), 200);
}
onMounted(() => {
  if (window.parent === window) return;
  window.addEventListener("message", onMessage);
  report({ state: "ready" });
});
onBeforeUnmount(() => { window.removeEventListener("message", onMessage); unwatch?.(); ws?.close(); });
</script>

<template><div /></template>
