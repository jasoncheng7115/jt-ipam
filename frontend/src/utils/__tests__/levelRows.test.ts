import { describe, expect, it } from "vitest";
import { levelOrder, levelRowsOf, moveLevelRow, resizeLevelRows, type SpareRow } from "@/utils/levelRows";

const mm = (r: { mm: number }[]) => r.map((x) => x.mm);

describe("層架各層的編輯列", () => {
  it("沒動過就不送順序", () => {
    expect(levelOrder(levelRowsOf(3, [1, 2, 3], 9), 3)).toBeNull();
  });
  it("9 層加第 10 層、拖到最下面：新的在第 1 層，其餘都往上一層", () => {
    const nine = levelRowsOf(9, [11, 12, 13, 14, 15, 16, 17, 18, 19], 300);
    const ten = resizeLevelRows(nine, 10, 300);
    expect(levelOrder(ten, 9)).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, null]);
    const moved = moveLevelRow(ten, 9, 0);
    expect(levelOrder(moved, 9)).toEqual([null, 1, 2, 3, 4, 5, 6, 7, 8, 9]);
    expect(mm(moved)).toEqual([300, 11, 12, 13, 14, 15, 16, 17, 18, 19]);
  });
  it("減回原本的層數：先拿掉剛加的那一層，不是最上面那一層", () => {
    const rows = moveLevelRow(resizeLevelRows(levelRowsOf(3, [1, 2, 3], 9), 4, 9), 3, 0);
    expect(levelOrder(resizeLevelRows(rows, 3, 9), 3)).toBeNull();
  });
  it("減到比原本少：從最上面拿，順序要送出去", () => {
    expect(levelOrder(resizeLevelRows(levelRowsOf(3, null, 9), 2, 9), 3)).toEqual([1, 2]);
  });
  it("打字改層數時經過很小的數字，順序與高度都還在", () => {
    const spare: SpareRow[] = [];
    let rows = moveLevelRow(levelRowsOf(9, [11, 12, 13, 14, 15, 16, 17, 18, 19], 300), 0, 3);
    const before = levelOrder(rows, 9);
    rows = resizeLevelRows(rows, 1, 300, spare);
    expect(rows).toHaveLength(1);
    rows = resizeLevelRows(rows, 10, 300, spare);
    expect(levelOrder(rows, 9)).toEqual([...before!, null]);
    expect(mm(rows)).toEqual([12, 13, 14, 11, 15, 16, 17, 18, 19, 300]);
  });
  it("拖到範圍外不動", () => {
    const rows = levelRowsOf(2, null, 9);
    expect(moveLevelRow(rows, 0, 5)).toBe(rows);
  });
});
