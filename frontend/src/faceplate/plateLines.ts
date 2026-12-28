/** 設備圖描述的來源。開發與測試直接用整份；打包時 vite.config.ts 把這個檔換成分好的（shards.ts） */
import raw from "./models.txt?raw";

/** 一開始就有的行 */
export const COMMON: string = raw;
export const WORDS: Record<string, string> = {};
export const FILES: Record<string, () => Promise<{ default: string }>> = {};
