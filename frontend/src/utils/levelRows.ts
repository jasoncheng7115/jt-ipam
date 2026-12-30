/**
 * 層架「每層高度」的編輯列：可以拖曳改變順序，裝置跟著原本那一層走（使用者 2026-12-29）。
 *
 * 陣列永遠由第 1 層（最底）起算，跟 `level_heights` 一樣；畫面上的上下順序由 levelEditOrder 決定。
 * 每一列記得自己原本是第幾層，存檔時整份送給後端（`level_order`），裝置才搬得對。
 */
export interface LevelRow { id: number; from: number | null; mm: number }

let next = 0;
export const levelRow = (from: number | null, mm: number): LevelRow => ({ id: ++next, from, mm });

/** 既有機櫃的列：第 i 列＝第 i+1 層；沒有逐層資料的用同一個高度。 */
export const levelRowsOf = (count: number, heights: number[] | null | undefined, fill: number): LevelRow[] =>
  Array.from({ length: Math.max(0, count) }, (_, i) => levelRow(i + 1, heights?.[i] ?? fill));

/** 層數變少時拿掉的列與它原本的位置 */
export type SpareRow = { row: LevelRow; at: number };

/**
 * 層數改了：多的加在最上面（新的一層）；少的先拿掉還沒存過的新層，再從最上面拿。
 * 拿掉的先留在 `spare`，層數加回來時放回原位：把「9」改成「10」打字時會先經過「1」，不可以因此忘了
 * 每一層原本是第幾層。
 */
export function resizeLevelRows(rows: LevelRow[], count: number, fill: number, spare: SpareRow[] = []): LevelRow[] {
  const out = [...rows];
  while (out.length > Math.max(0, count)) {
    const fresh = out.map((r) => r.from === null).lastIndexOf(true);
    const at = fresh >= 0 ? fresh : out.length - 1;
    spare.push({ row: out.splice(at, 1)[0], at });
  }
  while (out.length < count) {
    const back = spare.pop();
    if (back) out.splice(Math.min(back.at, out.length), 0, back.row);
    else out.push(levelRow(null, fill));
  }
  return out;
}

export function moveLevelRow(rows: LevelRow[], from: number, to: number): LevelRow[] {
  if (from === to || !rows[from] || to < 0 || to >= rows.length) return rows;
  const out = [...rows];
  out.splice(to, 0, ...out.splice(from, 1));
  return out;
}

/** 送給後端的順序；跟原本完全一樣時是 null（不必送）。 */
export function levelOrder(rows: LevelRow[], before: number): (number | null)[] | null {
  const same = rows.length === before && rows.every((r, i) => r.from === i + 1);
  return same ? null : rows.map((r) => r.from);
}
