import type { Locator } from "@playwright/test";

/** 等到元素的位置與大小連續 12 幀沒有變（切換模式時工具列會多一行，圖要移一下）；之後量到的座標才能拿來拖曳 */
export async function still(l: Locator): Promise<void> {
  await l.evaluate(async (el) => {
    let was = "", same = 0;
    for (let i = 0; i < 600 && same < 12; i++) {
      await new Promise((ok) => requestAnimationFrame(ok));
      const r = el.getBoundingClientRect(), now = [r.x, r.y, r.width, r.height].join();
      same = now === was ? same + 1 : 0; was = now;
    }
    if (same < 12) throw new Error("圖一直在動");
  });
}
