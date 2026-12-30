/**
 * LLM 供應商選錯時要直接講要改什麼（客戶 2026-12-15），以及嵌入模型輸出太長時請它縮短。
 * 這裡真的起一台只講 OpenAI API 的伺服器（像 LiteLLM），後端真的連過去。
 */
import { createServer, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { test, expect, type Page } from "@playwright/test";

/** 後端跟測試不在同一個網路命名空間時，後端用哪個位址連得到這台測試機 */
const FROM_BACKEND = process.env.E2E_HOST_FROM_BACKEND || "";
const ADMIN_USER = process.env.E2E_ADMIN_USER || "admin";
const ADMIN_PASS = process.env.E2E_ADMIN_PASS || "";
test.skip(!ADMIN_PASS, "需要 E2E_ADMIN_PASS");

type Hit = { path: string; body: any };
const hits: Hit[] = [];
let server: Server;
let base = "";

test.beforeAll(async () => {
  server = createServer((req, res) => {
    let raw = "";
    req.on("data", (c) => { raw += c; });
    req.on("end", () => {
      const body = raw ? JSON.parse(raw) : null;
      hits.push({ path: req.url ?? "", body });
      const send = (status: number, data: unknown) => {
        res.writeHead(status, { "Content-Type": "application/json" });
        res.end(JSON.stringify(data));
      };
      if (req.url === "/v1/models") return send(200, { object: "list", data: [{ id: "qwen3-chat" }, { id: "qwen3-embedding" }] });
      if (req.url === "/v1/embeddings") {
        const n = body?.dimensions ?? 4096;
        return send(200, { data: [{ index: 0, embedding: Array.from({ length: n }, () => 0.01) }] });
      }
      return send(404, { detail: "Not Found" });
    });
  });
  await new Promise<void>((ok) => server.listen(0, FROM_BACKEND ? "0.0.0.0" : "127.0.0.1", ok));
  base = `http://${FROM_BACKEND || "127.0.0.1"}:${(server.address() as AddressInfo).port}/v1`;
});
test.afterAll(async () => { await new Promise((ok) => server.close(ok)); });

async function login(page: Page) {
  await page.goto("/login");
  await page.getByPlaceholder(/帳號|Username/).fill(ADMIN_USER);
  await page.getByPlaceholder(/密碼|Password/).fill(ADMIN_PASS);
  await page.getByRole("button", { name: "登入", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login/, { timeout: 60_000 });
}

async function api(page: Page, method: string, body?: Record<string, unknown>) {
  return page.evaluate(async ([m, b]) => {
    const r = await fetch("/api/v1/system/llm", {
      method: m as string,
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${sessionStorage.getItem("access_token")}` },
      body: b ? JSON.stringify(b) : undefined,
    });
    if (!r.ok) throw new Error(`${m} ${r.status} ${await r.text()}`);
    return r.json();
  }, [method, body] as const);
}

test("供應商選錯：講出對方是哪一種、要改成哪個選項；改對之後嵌入模型會被要求縮短", async ({ page }) => {
  await login(page);
  const before = await api(page, "GET");
  try {
    await api(page, "PATCH", { enabled: true, provider: "ollama", url: base, chat_model: "qwen3-chat", embedding_model: "qwen3-embedding", embedding_base_url: "" });
    await page.goto("/llm");
    // 模型清單、維度檢查、思考檢查都講同一件事，不是光一句 404
    const wrong = page.getByText("這台 LLM 伺服器是 OpenAI 相容的服務");
    await expect(wrong.first()).toBeVisible({ timeout: 60_000 });
    // 完整顯示，不可以在「該怎麼做」之前就被截斷
    await expect(page.getByTestId("models-error")).toContainText("改成「OpenAI 相容端點」");
    await page.getByTestId("think-check").click();
    await expect(page.getByTestId("think-results")).toContainText("OpenAI 相容端點", { timeout: 60_000 });
    await expect(page.getByText(/檢查失敗|失敗/).filter({ hasText: "OpenAI 相容端點" }).first()).toBeVisible();
    await page.locator(".n-card", { has: page.getByTestId("embedding-url") }).first().screenshot({ path: "test-results/llm-wrong-provider.png" });

    hits.length = 0;
    await api(page, "PATCH", { provider: "openai" });
    await page.reload();
    await expect(page.getByText("已請它直接輸出 768 維")).toBeVisible({ timeout: 60_000 });
    await expect(wrong).toHaveCount(0);
    expect(hits.some((h) => h.path === "/v1/embeddings" && h.body?.dimensions === 768)).toBe(true);
    await page.locator(".n-card", { has: page.getByTestId("embedding-url") }).first().screenshot({ path: "test-results/llm-embedding-shortened.png" });
  } finally {
    await api(page, "PATCH", {
      enabled: before.enabled, provider: before.provider, embedding_base_url: before.embedding_base_url ?? "",
      ...(before.url ? { url: before.url } : {}),
      ...(before.chat_model ? { chat_model: before.chat_model } : {}),
      ...(before.embedding_model ? { embedding_model: before.embedding_model } : {}),
    });
  }
});
