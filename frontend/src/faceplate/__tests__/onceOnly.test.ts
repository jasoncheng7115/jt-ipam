/** 沒有背面照片的排插：插座與進線孔只有一組，正面畫了全部就不在背面再畫一份。 */
import { expect, it } from "vitest";
import { planOf } from "../index";
import { loadLibrary } from "./library";

const count = (s: string, k: string) => (s.match(new RegExp(`[:,]${k}\\b`, "g")) ?? []).length;

it("draws the outlets and the inlet of a PDU once, never on both sides", () => {
  const lib = loadLibrary(), find = (n: string) => planOf(lib.find((m) => `${m.manufacturer} ${m.model}` === n)!);
  const pdu = find("APC AP7921B");
  expect([count(pdu.front, "out"), count(pdu.rear, "out"), count(pdu.front, "in"), count(pdu.rear, "in")]).toEqual([8, 0, 1, 0]);
  expect(count(find("APC AP7811B").rear, "in")).toBe(0);
  expect(count(find("Pultimo 701BA8PP").rear, "in")).toBe(1);        // 正面看不到進線孔的，背面照樣有
  const twice = lib.filter((m) => m.components.outlets.length).filter((m) => { const p = planOf(m), n = m.components.outlets.length; return count(p.front, "out") >= n && count(p.rear, "out") >= n; }).map((m) => `${m.manufacturer} ${m.model}`);
  expect(twice).toEqual([]);
});
