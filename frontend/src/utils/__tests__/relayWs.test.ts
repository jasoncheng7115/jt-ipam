import { beforeEach, describe, expect, it, vi } from "vitest";
import { consoleEndpoint, reloadOnce, watchCsp } from "@/utils/relayWs";

const same = (path: string, ticket: string) => `wss://ipam.example.net${path}?ticket=${ticket}`;

describe("consoleEndpoint", () => {
  it("uses jt-ipam when the ticket names no node", () => {
    for (const relay of [undefined, null]) {
      expect(consoleEndpoint({ ticket: "t1", ws_path: "/ws", relay }, same))
        .toEqual({ url: "wss://ipam.example.net/ws?ticket=t1", hello: {}, relay: "" });
    }
  });
  it("sends the ticket in the first message, never in the node's URL", () => {
    const e = consoleEndpoint({ ticket: "t2", relay: { url: "wss://relay1.example.net/relay/v1/rdp", name: "r1" } }, same);
    expect(e).toEqual({ url: "wss://relay1.example.net/relay/v1/rdp", hello: { ticket: "t2" }, relay: "r1" });
    expect(e.url).not.toContain("t2");
  });
});

describe("watchCsp", () => {
  const fire = (directive: string, uri: string) => {
    const e = new Event("securitypolicyviolation");
    Object.assign(e, { effectiveDirective: directive, blockedURI: uri });
    document.dispatchEvent(e);
  };
  it("reports only the node's own address, until stopped", () => {
    const hit = vi.fn();
    const stop = watchCsp("wss://relay1.example.net:9443/relay/v1/rdp", hit);
    fire("connect-src", "wss://other.example.net");
    fire("img-src", "wss://relay1.example.net:9443");
    expect(hit).not.toHaveBeenCalled();
    fire("connect-src", "wss://relay1.example.net:9443/relay/v1/rdp");
    expect(hit).toHaveBeenCalledTimes(1);
    stop();
    fire("connect-src", "wss://relay1.example.net:9443/relay/v1/rdp");
    expect(hit).toHaveBeenCalledTimes(1);
  });
});

describe("reloadOnce", () => {
  beforeEach(() => sessionStorage.clear());
  it("reloads once and then gives up, so the page cannot loop", () => {
    const reload = vi.fn();
    expect(reloadOnce(reload)).toBe(true);
    expect(reloadOnce(reload)).toBe(false);
    expect(reload).toHaveBeenCalledTimes(1);
  });
});
