import { describe, expect, test } from "bun:test";

const runCli = (args: readonly string[]) =>
  Bun.spawnSync({
    cmd: [process.execPath, "run", "src/cli.ts", ...args],
    stdout: "pipe",
    stderr: "pipe",
  });

describe("CLI", () => {
  test("prints root help", () => {
    const result = runCli(["--help"]);

    expect(result.exitCode).toBe(0);
    expect(result.stdout.toString()).toContain("Olive Young Reviews CLI");
  });

  test("normalizes a product id as one JSON success object", () => {
    const result = runCli(["normalize-product", "--goods-number", "A000000239676"]);

    expect(result.exitCode).toBe(0);
    expect(result.stderr.toString()).toBe("");
    const parsed = JSON.parse(result.stdout.toString());
    expect(parsed).toMatchObject({
      ok: true,
      command: "normalize-product",
      result: { goodsNumber: "A000000239676", source: "goodsNumber" },
    });
  });

  test("prints invalid command as one JSON failure object", () => {
    const result = runCli(["bad-command"]);

    expect(result.exitCode).not.toBe(0);
    expect(result.stderr.toString()).toBe("");
    const parsed = JSON.parse(result.stdout.toString());
    expect(parsed).toMatchObject({
      ok: false,
      command: "bad-command",
      error: {
        code: "invalid_request",
        recoverable: true,
        recoveryAction: { kind: "inspect_tool_help" },
      },
    });
  });
});
