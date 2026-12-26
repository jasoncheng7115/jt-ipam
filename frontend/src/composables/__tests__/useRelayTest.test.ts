import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({ startTest: vi.fn(), finishTest: vi.fn() }));
vi.mock("@/api/relayNodes", () => ({ Relay: api }));
vi.mock("@/utils/wsError", () => ({ srvText: (e?: { message?: string }) => e?.message ?? "" }));
import { testRelayNode } from "@/composables/useRelayTest";

const frame = () => document.querySelector("iframe") as HTMLIFrameElement;
/** 等內嵌頁掛上去，再假裝它送訊息 */
async function say(data: object, source?: Window | null, origin = location.origin) {
  await vi.waitFor(() => expect(frame()).toBeTruthy());
  window.dispatchEvent(new MessageEvent("message", { data, origin, source: source === undefined ? frame().contentWindow : source }));
}

describe("testRelayNode", () => {
  beforeEach(() => {
    document.body.innerHTML = "";
    api.startTest.mockReset().mockResolvedValue({ ticket: "tk", url: "wss://relay1.example.net/relay/v1/check", page: "about:blank" });
    api.finishTest.mockReset().mockResolvedValue({ id: "n1" });
  });

  it("sends the answer from the embedded page back and removes the page", async () => {
    const done = testRelayNode("n1");
    await say({ source: "relay-check", state: "ready" });
    await say({ source: "relay-check", state: "ok", answer: "42" });
    expect(await done).toEqual({ id: "n1" });
    expect(api.finishTest).toHaveBeenCalledWith("n1", "42");
    expect(frame()).toBeNull();
  });

  it("ignores messages from other windows or origins", async () => {
    const done = testRelayNode("n1", { pageWait: 300 });
    const outcome = expect(done).rejects.toMatchObject({ problem: "page" });
    await say({ source: "relay-check", state: "ok", answer: "forged" }, window);
    await say({ source: "relay-check", state: "ok", answer: "forged" }, undefined, "https://evil.example.net");
    await outcome;
    expect(api.finishTest).not.toHaveBeenCalled();
  });

  it("tells a page that never loads from a node that never answers", async () => {
    await expect(testRelayNode("n1", { pageWait: 20 })).rejects.toMatchObject({ problem: "page" });
    const done = testRelayNode("n1", { wait: 20 });
    const outcome = expect(done).rejects.toMatchObject({ problem: "unreachable" });
    await say({ source: "relay-check", state: "ready" });
    await outcome;
  });

  it("passes on why the page or the node refused", async () => {
    const done = testRelayNode("n1");
    const outcome = expect(done).rejects.toMatchObject({ problem: "refused", detail: "expired" });
    await say({ source: "relay-check", state: "refused", error: { message: "expired" } });
    await outcome;
    expect(frame()).toBeNull();
  });
});
