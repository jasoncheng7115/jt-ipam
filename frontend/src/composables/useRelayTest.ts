/**
 * 從管理員的瀏覽器測試轉送節點：在看不見的 iframe 裡實際連一次，拿回節點從 jt-ipam 換到的答案。
 * 通過就證明了瀏覽器到節點（網路、防火牆、憑證）、節點到 jt-ipam，以及連線頁的設定都對。
 */
import { Relay, type RelayNode } from "@/api/relayNodes";
import { srvText, type ServerMessage } from "@/utils/wsError";

export type RelayTestProblem = "page" | "blocked" | "unreachable" | "refused";
export class RelayTestError extends Error {
  constructor(readonly problem: RelayTestProblem, readonly detail = "") { super(problem); }
}

export async function testRelayNode(id: string, { pageWait = 15_000, wait = 20_000 } = {}): Promise<RelayNode> {
  const { ticket, url, page } = await Relay.startTest(id);
  const frame = document.createElement("iframe");
  frame.style.display = "none";
  frame.src = page;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let onMessage: ((e: MessageEvent) => void) | undefined;
  try {
    const answer = await new Promise<string>((resolve, reject) => {
      const limit = (ms: number, problem: RelayTestProblem) => {
        clearTimeout(timer);
        timer = setTimeout(() => reject(new RelayTestError(problem)), ms);
      };
      onMessage = (e) => {
        if (e.origin !== location.origin || e.source !== frame.contentWindow || e.data?.source !== "relay-check") return;
        const r = e.data as { state: string; answer?: string; error?: ServerMessage };
        if (r.state === "ready") {
          limit(wait, "unreachable");
          frame.contentWindow?.postMessage({ source: "relay-admin", url, ticket }, location.origin);
        } else if (r.state === "ok") resolve(String(r.answer));
        else reject(new RelayTestError(r.state as RelayTestProblem, srvText(r.error)));
      };
      window.addEventListener("message", onMessage);
      limit(pageWait, "page");              // 內嵌頁沒有載入：反向代理沒有把這一頁交給 jt-ipam
      document.body.appendChild(frame);
    });
    return await Relay.finishTest(id, answer);
  } finally {
    clearTimeout(timer);
    if (onMessage) window.removeEventListener("message", onMessage);
    frame.remove();
  }
}
