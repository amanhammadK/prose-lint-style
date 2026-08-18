import { describe, it, expect } from "vitest";
import { process, validate } from "../src/starter.js";
describe("brand-voice-model", () => {
  it("should process data", async () => {
    const r = await process({ test: true });
    expect(r).toHaveProperty("status", "processed");
  });
  it("should validate config", async () => {
    const r = await validate({ name: "test" });
    expect(r).toHaveProperty("valid", true);
  });
});
