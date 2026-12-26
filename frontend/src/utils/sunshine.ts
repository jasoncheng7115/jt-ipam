import type { SunshineConfig, SunshineHostWrite, SunshineSessionRow } from "@/api/sunshineAdmin";

type T = (key: string, params?: Record<string, unknown>) => string;

/** 秒數寫成「30 秒」「10 分鐘」「2 小時」 */
export function sunshineKeep(t: T, seconds: number): string {
  if (seconds < 60 || seconds % 60) return t("sunshine.n_seconds", { n: seconds });
  const m = seconds / 60;
  return m >= 60 && m % 60 === 0 ? t("sunshine.n_hours", { n: m / 60 }) : t("sunshine.n_minutes", { n: m });
}

/** 為什麼結束：sun_ 開頭的是錯誤代碼，跟播放器顯示的同一份文字 */
export function sunshineReason(t: T, te: (key: string) => boolean, reason: string | null): string {
  if (!reason) return "";
  const key = reason.startsWith("sun_") ? `errors.${reason}` : `sunshine.end_${reason}`;
  return te(key) ? t(key) : reason;
}

export function sunshineStream(r: Pick<SunshineSessionRow, "stream" | "stats">): string {
  const s = r.stream;
  if (!s?.codec) return "";
  const rate = r.stats?.kbps ? ` · ${(r.stats.kbps / 1000).toFixed(1)} Mbit/s` : "";
  return `${s.codec.toUpperCase()} · ${s.width}×${s.height} · ${s.fps} fps${rate}`;
}

const DEFAULTS = { enabled: true, base_port: 47989, max_width: 1920, max_height: 1080, max_fps: 30, max_bitrate_kbps: 20000 };

/** 設定內容轉成表單；還沒有設定過就用預設值（開著，存檔就能用） */
export function sunshineForm(c: SunshineConfig | null): SunshineHostWrite {
  return {
    revision: c?.revision ?? 0,
    ...Object.fromEntries(Object.entries(DEFAULTS).map(([k, v]) => [k, c ? c[k as keyof typeof DEFAULTS] : v])) as typeof DEFAULTS,
    apps: (c?.apps ?? []).map((a) => ({ ...a })),
    user_ids: (c?.users ?? []).map((u) => u.id),
    group_ids: (c?.groups ?? []).map((g) => g.id),
  };
}

/** 兩份設定的內容是不是一樣（不看版次與順序） */
export function sameSunshineForm(a: SunshineHostWrite, b: SunshineHostWrite): boolean {
  const key = (f: SunshineHostWrite) => JSON.stringify([
    ...Object.keys(DEFAULTS).map((k) => f[k as keyof typeof DEFAULTS]),
    f.apps.map((x) => [x.app_id, x.name, x.note, x.end_mode, x.keep_seconds]),
    [...f.user_ids].sort(), [...f.group_ids].sort(),
  ]);
  return key(a) === key(b);
}
