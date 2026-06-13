export const oliveYoungProductIdPattern = /^A\d{12}$/;

export type ProductIdentifierResult = {
  readonly goodsNumber: string;
  readonly source: "goodsNumber" | "productUrl";
  readonly productUrl?: string;
};

export class ProductIdentifierError extends Error {
  override readonly name = "ProductIdentifierError";
  readonly code = "invalid_parameter";
  readonly parameter: string;
  readonly expected =
    "Olive Young goods number like A000000239676, or a product URL with a goodsNo query parameter.";
  readonly actual: unknown;
  readonly recoverable = true;
  readonly retryable = false;

  constructor(parameter: string, actual: unknown, message: string) {
    super(message);
    this.parameter = parameter;
    this.actual = actual;
  }
}

export const normalizeGoodsNumber = (value: string): string => value.trim();

export const isOliveYoungGoodsNumber = (value: string): boolean =>
  oliveYoungProductIdPattern.test(normalizeGoodsNumber(value));

export const parseGoodsNumberFromProductUrl = (value: string): string | undefined => {
  try {
    const url = new URL(value);
    const goodsNo = url.searchParams.get("goodsNo");
    if (goodsNo === null) {
      return undefined;
    }

    const normalized = normalizeGoodsNumber(goodsNo);
    return isOliveYoungGoodsNumber(normalized) ? normalized : undefined;
  } catch {
    return undefined;
  }
};

export const resolveProductIdentifier = (input: {
  readonly goodsNumber?: string;
  readonly productUrl?: string;
}): ProductIdentifierResult => {
  if (input.goodsNumber !== undefined) {
    const goodsNumber = normalizeGoodsNumber(input.goodsNumber);
    if (!isOliveYoungGoodsNumber(goodsNumber)) {
      throw new ProductIdentifierError(
        "goodsNumber",
        input.goodsNumber,
        "goodsNumber must be an Olive Young product id like A000000239676.",
      );
    }

    return { goodsNumber, source: "goodsNumber" };
  }

  if (input.productUrl !== undefined) {
    const goodsNumber = parseGoodsNumberFromProductUrl(input.productUrl);
    if (goodsNumber === undefined) {
      throw new ProductIdentifierError(
        "productUrl",
        input.productUrl,
        "productUrl must include a valid goodsNo query parameter like A000000239676.",
      );
    }

    return { goodsNumber, source: "productUrl", productUrl: input.productUrl };
  }

  throw new ProductIdentifierError(
    "goodsNumber",
    undefined,
    "Provide goodsNumber or productUrl.",
  );
};
