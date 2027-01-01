/** 型號的插槽：名稱、種類，與可抽換電源的電源埠。跟畫圖分開放，選型號的表單不必載入整套設備圖。 */
import type { ModelComponents, ModelPower } from "@/api/deviceModels";

/** 插槽名稱 → 種類；看不出來的回 null */
export function bayKind(name: string): "psu" | "fan" | "pcie" | "drive" | "od" | "fd" | "slim" | "card" | "mb" | null {
  if (/5\.25/.test(name)) return "od";
  if (/external 3\.5/i.test(name)) return "fd";
  if (/^motherboard\b/i.test(name)) return "mb";
  if (/^slim bay/i.test(name)) return "slim";
  if (/^(psu|psm|pem|ps[-# ]?[\dabc]|pwr|power(?! tray)|pm ?\d|ps\d|piu|pdm\d)|^\d+\/(?:pt\d-)?p[sm][-\d]/i.test(name)) return "psu";
  if (/fan|^(?:\d+\/)?ft\d|^f\d$|cooling|blower/i.test(name)) return "fan";
  if (/^m\.?2|nvme m\.|transceiver|sfp|^c\d+$|^ethernet|optic/i.test(name)) return null;
  if (/pci|riser|ocp|flexlom|lom|mezz|^aiom|^adapter \d/i.test(name)) return "pcie";
  if (/drive|hdd|ssd|disk|\bbay ?\d|^nvme ?\d|^sata\/sas/i.test(name)) return "drive";
  if (/slot|line ?-?card|fpc|lpu|mpu|sfu|supervisor|module|linecard|fabric|sic|mic\d|pic ?\d|^\d+(\/\d+)?$|^[a-l]$|^s\d+$|lc ?\d|expansion|extension|^vim|^(?:pim|nim|sm|v?wic|vic|vic-wic|nm|ehwic-?|spa|rs?p|s?re|cb|cb-re|sf|l?mic|mpm|cpm|cma|ctm|mm|sru|cmu|ipu|card) ?[\da-b]?\d*$|interface card/i.test(name)) return "card";
  return null;
}
/** 插槽的名稱。型號庫存的是 `{key, name, kind…}`，舊資料只有名稱；畫圖只看名稱 */
export const bayNames = (c: { bays?: ModelComponents["bays"] }): string[] => (c.bays ?? []).map((b) => (typeof b === "string" ? b : b.name));
/** 電源埠：規格沒列電源、但有電源插槽的（可抽換的電源），一個插槽一個，名稱與後端套用時建立的相同 */
export const powerOf = (c: Pick<ModelComponents, "power" | "bays">): ModelPower[] =>
  c.power.length ? c.power : (c.bays ?? []).filter((b) => (typeof b === "string" ? bayKind(b) : b.kind) === "psu").map((b) => ({ name: typeof b === "string" ? b : b.name }));
