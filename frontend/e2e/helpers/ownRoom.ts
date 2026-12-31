/** 這支 spec 自己的機房（找不到才建）。不可以拿「第一個機房」來放機櫃：那可能是別的測試正在數設備的那一間（2026-12-31）。 */
export async function ownRoom(get: (u: string) => Promise<{ items: { id: string; name: string }[] }>, post: (u: string, data: object) => Promise<{ id: string }>, spec: string): Promise<string> {
  const name = `e2e ${spec}`;
  return ((await get("/locations?page_size=500")).items.find((x) => x.name === name) ?? (await post("/locations", { name }))).id;
}
