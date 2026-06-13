import { describe, expect, test } from "bun:test";

import { createOliveYoungReviewsToolset } from "../src/toolset.ts";

describe("oliveyoung reviews toolset", () => {
  test("exposes required discovery methods and operation specs", () => {
    const toolset = createOliveYoungReviewsToolset();

    expect(toolset.id).toBe("oliveyoung-reviews");
    expect(toolset.help().operations.map((operation) => operation.name)).toEqual([
      "normalize-product",
      "fetch-reviews",
    ]);
    expect(toolset.getCommandHelp("fetch-reviews")?.examples[0]).toEqual({
      goodsNumber: "A000000239676",
      count: 50,
      size: 20,
      sortType: "DATETIME_DESC",
      reviewType: "ALL",
    });
  });

  test("normalizes a product URL without network access", async () => {
    const toolset = createOliveYoungReviewsToolset();

    const result = await toolset.execute("normalize-product", {
      productUrl: "https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=A000000239676",
    });

    expect(result).toMatchObject({
      goodsNumber: "A000000239676",
      source: "productUrl",
    });
  });

  test("execute accepts the normalized input returned by validateInput", async () => {
    const toolset = createOliveYoungReviewsToolset();
    const validation = toolset.validateInput("normalize-product", {
      goodsNumber: "A000000239676",
    });

    expect(validation.ok).toBe(true);
    if (validation.ok) {
      await expect(toolset.execute("normalize-product", validation.input)).resolves.toMatchObject({
        goodsNumber: "A000000239676",
        source: "goodsNumber",
      });
    }
  });

  test("returns structured recovery metadata for known validation failures", () => {
    const toolset = createOliveYoungReviewsToolset();

    expect(toolset.validateInput("missing", {})).toMatchObject({
      ok: false,
      error: {
        code: "invalid_request",
        recoverable: true,
        retryable: false,
        recoveryAction: { kind: "inspect_tool_help" },
      },
    });
    expect(toolset.validateInput("fetch-reviews", "bad")).toMatchObject({
      ok: false,
      error: {
        code: "invalid_request",
        operationName: "fetch-reviews",
        recoverable: true,
        recoveryAction: { kind: "inspect_command_help", operationName: "fetch-reviews" },
      },
    });
    expect(toolset.validateInput("fetch-reviews", {})).toMatchObject({
      ok: false,
      error: {
        code: "missing_parameter",
        parameter: "goodsNumber",
      },
    });
    expect(toolset.validateInput("fetch-reviews", { goodsNumber: "bad" })).toMatchObject({
      ok: false,
      error: {
        code: "invalid_parameter",
        parameter: "goodsNumber",
        actual: "bad",
      },
    });
    expect(toolset.validateInput("fetch-reviews", { goodsNumber: "A000000239676", extra: true })).toMatchObject({
      ok: false,
      error: {
        code: "unknown_parameter",
        parameter: "extra",
      },
    });
  });

  test("valid examples pass validation", () => {
    const toolset = createOliveYoungReviewsToolset();

    for (const operation of toolset.listOperations()) {
      const spec = toolset.getCommandHelp(operation.name);
      expect(spec).toBeDefined();
      for (const example of spec?.examples ?? []) {
        expect(toolset.validateInput(operation.name, example).ok).toBe(true);
      }
    }
  });
});
