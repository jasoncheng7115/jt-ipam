import { describe, expect, it } from "vitest";
import { looseMatch } from "../looseMatch";

describe("loose match", () => {
  it("finds a model however the dashes and blanks are typed", () => {
    for (const q of ["", "x13saz f", "x13sazf", "supermicro X13SAZ-F", "saz super", "  "]) expect(looseMatch(q, "Supermicro X13SAZ-F"), q).toBe(true);
    expect(looseMatch("x13sae", "Supermicro X13SAZ-F")).toBe(false);
    expect(looseMatch("sfp+", "2 x RJ45 10G, 1 x SFP 1G")).toBe(false);
  });
});
