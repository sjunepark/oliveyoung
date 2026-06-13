import { OliveYoungReviewsClient, OliveYoungSourceError } from "./client.ts";
import { isOliveYoungGoodsNumber, parseGoodsNumberFromProductUrl, resolveProductIdentifier } from "./product.ts";

export type OliveYoungToolRunContext = {
  readonly signal?: AbortSignal;
};

export const oliveYoungOperationNames = ["normalize-product", "fetch-reviews"] as const;

export type OliveYoungOperationName = (typeof oliveYoungOperationNames)[number];

export type OliveYoungOperationSummary = {
  readonly name: OliveYoungOperationName;
  readonly label: string;
  readonly description: string;
};

export type OliveYoungOperationSpec = OliveYoungOperationSummary & {
  readonly inputJsonSchema: unknown;
  readonly resultJsonSchema: unknown;
  readonly requiredInputKeys: readonly string[];
  readonly examples: readonly Record<string, unknown>[];
  readonly limitations: readonly string[];
  readonly resultSummary: string;
};

export type OliveYoungToolsetHelp = {
  readonly id: "oliveyoung-reviews";
  readonly label: string;
  readonly description: string;
  readonly usage: string;
  readonly operations: readonly OliveYoungOperationSummary[];
  readonly limitations: readonly string[];
};

export type OliveYoungValidationFailureCode =
  | "missing_parameter"
  | "invalid_parameter"
  | "unknown_parameter"
  | "invalid_request";

export type OliveYoungValidationRecoveryAction =
  | { readonly kind: "inspect_tool_help" }
  | { readonly kind: "inspect_command_help"; readonly operationName: OliveYoungOperationName };

export type OliveYoungValidationFailure = {
  readonly code: OliveYoungValidationFailureCode;
  readonly message: string;
  readonly operationName?: string | undefined;
  readonly parameter?: string | undefined;
  readonly reason?: string | undefined;
  readonly expected?: string | undefined;
  readonly actual?: unknown;
  readonly exampleInput?: Record<string, unknown> | undefined;
  readonly recoveryHint?: string | undefined;
  readonly recoveryAction?: OliveYoungValidationRecoveryAction | undefined;
  readonly recoverable: boolean;
  readonly retryable?: boolean | undefined;
};

export type OliveYoungValidationResult =
  | { readonly ok: true; readonly input: Record<string, unknown> }
  | { readonly ok: false; readonly error: OliveYoungValidationFailure };

export type OliveYoungSerializedError = {
  readonly name: string;
  readonly message: string;
  readonly code?: string | undefined;
  readonly recoverable?: boolean | undefined;
  readonly retryable?: boolean | undefined;
  readonly parameter?: string | undefined;
  readonly sourceUrl?: string | undefined;
  readonly recoveryHint?: string | undefined;
  readonly recoveryAction?: OliveYoungValidationRecoveryAction | undefined;
  readonly operationName?: string | undefined;
  readonly reason?: string | undefined;
  readonly expected?: string | undefined;
  readonly actual?: unknown;
  readonly exampleInput?: Record<string, unknown> | undefined;
  readonly status?: number | undefined;
  readonly contentType?: string | undefined;
};

export type OliveYoungToolset = {
  readonly id: "oliveyoung-reviews";
  readonly label: string;
  readonly description: string;
  readonly help: () => OliveYoungToolsetHelp;
  readonly listOperations: () => readonly OliveYoungOperationSummary[];
  readonly getOperation: (name: string) => OliveYoungOperationSpec | undefined;
  readonly getCommandHelp: (name: string) => OliveYoungOperationSpec | undefined;
  readonly validateInput: (name: string, input: unknown) => OliveYoungValidationResult;
  readonly execute: (
    name: string,
    input: Record<string, unknown>,
    context?: OliveYoungToolRunContext,
  ) => Promise<unknown>;
  readonly serializeError: (error: unknown) => OliveYoungSerializedError;
};

export class OliveYoungToolsetValidationError extends Error {
  override readonly name = "OliveYoungToolsetValidationError";
  readonly code = "validation_failed";
  readonly validation: OliveYoungValidationFailure;
  readonly operationName: string | undefined;
  readonly parameter: string | undefined;
  readonly reason: string | undefined;
  readonly expected: string | undefined;
  readonly actual: unknown;
  readonly exampleInput: Record<string, unknown> | undefined;
  readonly recoverable: boolean;
  readonly retryable: boolean | undefined;
  readonly recoveryHint: string | undefined;
  readonly recoveryAction: OliveYoungValidationRecoveryAction | undefined;

  constructor(validation: OliveYoungValidationFailure) {
    super(validation.message);
    this.validation = validation;
    this.operationName = validation.operationName;
    this.parameter = validation.parameter;
    this.reason = validation.reason;
    this.expected = validation.expected;
    this.actual = validation.actual;
    this.exampleInput = validation.exampleInput;
    this.recoverable = validation.recoverable;
    this.retryable = validation.retryable;
    this.recoveryHint = validation.recoveryHint;
    this.recoveryAction = validation.recoveryAction;
  }
}

const productInputSchema = {
  type: "object",
  additionalProperties: false,
  properties: {
    goodsNumber: {
      type: "string",
      pattern: "^A\\d{12}$",
      description: "Olive Young product id from the goodsNo URL parameter, for example A000000239676.",
    },
    productUrl: {
      type: "string",
      format: "uri",
      description: "Olive Young product URL containing a goodsNo query parameter.",
    },
  },
  oneOf: [{ required: ["goodsNumber"] }, { required: ["productUrl"] }],
} as const;

const normalizedProductResultSchema = {
  type: "object",
  required: ["goodsNumber", "source", "references", "warnings"],
  properties: {
    goodsNumber: { type: "string" },
    source: { enum: ["goodsNumber", "productUrl"] },
    productUrl: { type: "string" },
    references: { type: "array" },
    warnings: { type: "array", items: { type: "string" } },
  },
} as const;

const fetchReviewsInputSchema = {
  type: "object",
  additionalProperties: false,
  properties: {
    goodsNumber: productInputSchema.properties.goodsNumber,
    productUrl: productInputSchema.properties.productUrl,
    count: {
      type: "integer",
      minimum: 1,
      maximum: 1000,
      default: 50,
      description: "Maximum number of deduplicated normalized reviews to return.",
    },
    size: {
      type: "integer",
      minimum: 1,
      maximum: 100,
      default: 20,
      description: "Cursor page size. 20 is verified; larger sizes may be capped by Olive Young.",
    },
    sortType: {
      type: "string",
      default: "DATETIME_DESC",
      description: "Olive Young review sort type. DATETIME_DESC is verified; ranked sorts are unverified.",
    },
    reviewType: {
      type: "string",
      default: "ALL",
      description: "Olive Young review filter. ALL is verified; photo/store filters are unverified.",
    },
    delayMs: {
      type: "integer",
      minimum: 0,
      maximum: 10000,
      default: 250,
      description: "Delay between cursor pages to keep source load modest.",
    },
    includeRaw: {
      type: "boolean",
      default: false,
      description: "Include raw Olive Young review objects in addition to normalized rows.",
    },
  },
  oneOf: [{ required: ["goodsNumber"] }, { required: ["productUrl"] }],
} as const;

const fetchReviewsResultSchema = {
  type: "object",
  required: ["goodsNumber", "reviews", "pagination", "metadata", "references", "warnings"],
  properties: {
    goodsNumber: { type: "string" },
    reviews: { type: "array", description: "Normalized flattened review rows." },
    rawReviews: { type: "array", description: "Raw source review objects when includeRaw is true." },
    pagination: { type: "object" },
    metadata: { type: "object" },
    references: { type: "array" },
    warnings: { type: "array", items: { type: "string" } },
  },
} as const;

const operationSpecs: readonly OliveYoungOperationSpec[] = [
  {
    name: "normalize-product",
    label: "Normalize Olive Young product id",
    description: "Validate a goodsNumber or extract it from an Olive Young product URL without network access.",
    inputJsonSchema: productInputSchema,
    resultJsonSchema: normalizedProductResultSchema,
    requiredInputKeys: ["goodsNumber or productUrl"],
    examples: [
      { goodsNumber: "A000000239676" },
      { productUrl: "https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=A000000239676" },
    ],
    limitations: ["Only goodsNo-style Olive Young product URLs are recognized."],
    resultSummary: "Returns the normalized Olive Young goodsNumber and source references.",
  },
  {
    name: "fetch-reviews",
    label: "Fetch Olive Young product reviews",
    description: "Warm up an Olive Young session, call the mobile cursor review JSON API, deduplicate by reviewId, and return normalized review rows.",
    inputJsonSchema: fetchReviewsInputSchema,
    resultJsonSchema: fetchReviewsResultSchema,
    requiredInputKeys: ["goodsNumber or productUrl"],
    examples: [
      { goodsNumber: "A000000239676", count: 50, size: 20, sortType: "DATETIME_DESC", reviewType: "ALL" },
      { productUrl: "https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=A000000239676", count: 20 },
    ],
    limitations: [
      "The cursor endpoint is session-gated; the client first performs a warmup GET to collect Olive Young cookies.",
      "DATETIME_DESC and ALL are verified. Other sortType and reviewType values are passed through but unverified.",
      "If Olive Young blocks plain fetch TLS fingerprints, use a browser fallback or a transport with Chrome impersonation outside this Node CLI.",
      "Respect Olive Young's terms, robots guidance, rate limits, and compliance requirements before scaling collection.",
    ],
    resultSummary: "Returns normalized reviews, pagination state, source metadata, references, and warnings.",
  },
];

const operationSpecByName = new Map(operationSpecs.map((spec) => [spec.name, spec]));

const summaries = operationSpecs.map(({ name, label, description }) => ({ name, label, description }));

const isOperationName = (name: string): name is OliveYoungOperationName =>
  oliveYoungOperationNames.includes(name as OliveYoungOperationName);

const safeActual = (value: unknown): unknown => {
  if (typeof value === "string") {
    return value.length > 120 ? `${value.slice(0, 117)}...` : value;
  }

  if (typeof value === "object" && value !== null) {
    const keys = Object.keys(value).slice(0, 20);
    return { type: Array.isArray(value) ? "array" : "object", keys };
  }

  return value;
};

const commandRecovery = (operationName: OliveYoungOperationName): OliveYoungValidationRecoveryAction => ({
  kind: "inspect_command_help",
  operationName,
});

const validationFailure = (input: {
  readonly code: OliveYoungValidationFailureCode;
  readonly message: string;
  readonly operationName?: OliveYoungOperationName | undefined;
  readonly parameter?: string | undefined;
  readonly reason?: string | undefined;
  readonly expected?: string | undefined;
  readonly actual?: unknown;
  readonly exampleInput?: Record<string, unknown> | undefined;
  readonly recoveryHint?: string | undefined;
  readonly recoveryAction?: OliveYoungValidationRecoveryAction | undefined;
  readonly retryable?: boolean | undefined;
}): OliveYoungValidationResult => ({
  ok: false,
  error: {
    ...input,
    recoverable: true,
    retryable: input.retryable ?? false,
  },
});

const isValidationResult = (
  value: Record<string, unknown> | OliveYoungValidationResult,
): value is OliveYoungValidationResult =>
  typeof (value as { readonly ok?: unknown }).ok === "boolean";

const requireObjectInput = (
  operationName: OliveYoungOperationName,
  input: unknown,
): Record<string, unknown> | OliveYoungValidationResult => {
  if (typeof input !== "object" || input === null || Array.isArray(input)) {
    return validationFailure({
      code: "invalid_request",
      message: `${operationName} input must be a JSON object.`,
      operationName,
      expected: "Object with goodsNumber or productUrl.",
      actual: safeActual(input),
      exampleInput: operationSpecByName.get(operationName)?.examples[0],
      recoveryAction: commandRecovery(operationName),
      recoveryHint: `Run \`oyreviews ${operationName} --help\` and pass flags that map to the documented JSON input.`,
    });
  }

  return input as Record<string, unknown>;
};

const rejectUnknownParameters = (
  operationName: OliveYoungOperationName,
  input: Record<string, unknown>,
  allowed: readonly string[],
): OliveYoungValidationResult | undefined => {
  const allowedSet = new Set(allowed);
  const unknown = Object.keys(input).find((key) => !allowedSet.has(key));
  if (unknown === undefined) {
    return undefined;
  }

  return validationFailure({
    code: "unknown_parameter",
    message: `${unknown} is not a supported parameter for ${operationName}.`,
    operationName,
    parameter: unknown,
    reason: "The input contains a field that this operation does not accept.",
    expected: `Allowed parameters: ${allowed.join(", ")}.`,
    actual: safeActual(input[unknown]),
    exampleInput: operationSpecByName.get(operationName)?.examples[0],
    recoveryAction: commandRecovery(operationName),
    recoveryHint: `Run \`oyreviews ${operationName} --help\` and remove --${unknown}.`,
  });
};

const validateProductFields = (
  operationName: OliveYoungOperationName,
  input: Record<string, unknown>,
): OliveYoungValidationResult | undefined => {
  const hasGoodsNumber = Object.hasOwn(input, "goodsNumber");
  const hasProductUrl = Object.hasOwn(input, "productUrl");

  if (!hasGoodsNumber && !hasProductUrl) {
    return validationFailure({
      code: "missing_parameter",
      message: "Provide goodsNumber or productUrl.",
      operationName,
      parameter: "goodsNumber",
      expected: "goodsNumber like A000000239676, or productUrl with goodsNo=A000000239676.",
      exampleInput: operationSpecByName.get(operationName)?.examples[0],
      recoveryAction: commandRecovery(operationName),
      recoveryHint: `Run \`oyreviews ${operationName} --help\` and provide --goods-number or --product-url.`,
    });
  }

  if (hasGoodsNumber && hasProductUrl) {
    return validationFailure({
      code: "invalid_parameter",
      message: "Provide only one product identifier: goodsNumber or productUrl.",
      operationName,
      parameter: "goodsNumber",
      reason: "goodsNumber and productUrl are mutually exclusive.",
      expected: "Exactly one of goodsNumber or productUrl.",
      exampleInput: operationSpecByName.get(operationName)?.examples[0],
      recoveryAction: commandRecovery(operationName),
      recoveryHint: "Remove one product identifier and retry.",
    });
  }

  if (hasGoodsNumber) {
    if (typeof input.goodsNumber !== "string" || !isOliveYoungGoodsNumber(input.goodsNumber)) {
      return validationFailure({
        code: "invalid_parameter",
        message: "goodsNumber must be an Olive Young product id like A000000239676.",
        operationName,
        parameter: "goodsNumber",
        reason: "Expected A followed by 12 digits.",
        expected: "A000000239676",
        actual: safeActual(input.goodsNumber),
        exampleInput: operationSpecByName.get(operationName)?.examples[0],
        recoveryAction: commandRecovery(operationName),
        recoveryHint: "Copy the goodsNo value from an Olive Young product URL.",
      });
    }
  }

  if (hasProductUrl) {
    if (typeof input.productUrl !== "string" || parseGoodsNumberFromProductUrl(input.productUrl) === undefined) {
      return validationFailure({
        code: "invalid_parameter",
        message: "productUrl must include a valid goodsNo query parameter.",
        operationName,
        parameter: "productUrl",
        reason: "Could not extract a goodsNo value shaped like A000000239676.",
        expected: "https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=A000000239676",
        actual: safeActual(input.productUrl),
        exampleInput: operationSpecByName.get(operationName)?.examples[1],
        recoveryAction: commandRecovery(operationName),
        recoveryHint: "Open the Olive Young product detail page and copy the URL containing goodsNo=... .",
      });
    }
  }

  return undefined;
};

const integerInRange = (
  operationName: OliveYoungOperationName,
  input: Record<string, unknown>,
  parameter: string,
  minimum: number,
  maximum: number,
): OliveYoungValidationResult | undefined => {
  if (!Object.hasOwn(input, parameter)) {
    return undefined;
  }

  const value = input[parameter];
  if (typeof value === "number" && Number.isInteger(value) && value >= minimum && value <= maximum) {
    return undefined;
  }

  return validationFailure({
    code: "invalid_parameter",
    message: `${parameter} must be an integer from ${minimum} to ${maximum}.`,
    operationName,
    parameter,
    reason: "The value is outside the accepted integer range.",
    expected: `${minimum}..${maximum}`,
    actual: safeActual(value),
    exampleInput: operationSpecByName.get(operationName)?.examples[0],
    recoveryAction: commandRecovery(operationName),
    recoveryHint: `Run \`oyreviews ${operationName} --help\` and choose a smaller ${parameter}.`,
  });
};

const optionalString = (
  operationName: OliveYoungOperationName,
  input: Record<string, unknown>,
  parameter: string,
): OliveYoungValidationResult | undefined => {
  if (!Object.hasOwn(input, parameter) || typeof input[parameter] === "string") {
    return undefined;
  }

  return validationFailure({
    code: "invalid_parameter",
    message: `${parameter} must be a string.`,
    operationName,
    parameter,
    expected: "String.",
    actual: safeActual(input[parameter]),
    exampleInput: operationSpecByName.get(operationName)?.examples[0],
    recoveryAction: commandRecovery(operationName),
  });
};

const optionalBoolean = (
  operationName: OliveYoungOperationName,
  input: Record<string, unknown>,
  parameter: string,
): OliveYoungValidationResult | undefined => {
  if (!Object.hasOwn(input, parameter) || typeof input[parameter] === "boolean") {
    return undefined;
  }

  return validationFailure({
    code: "invalid_parameter",
    message: `${parameter} must be true or false.`,
    operationName,
    parameter,
    expected: "Boolean.",
    actual: safeActual(input[parameter]),
    exampleInput: operationSpecByName.get(operationName)?.examples[0],
    recoveryAction: commandRecovery(operationName),
  });
};

const normalizeProductInput = (input: Record<string, unknown>): Record<string, unknown> => {
  const product = resolveProductIdentifier({
    ...(typeof input.goodsNumber === "string" ? { goodsNumber: input.goodsNumber } : {}),
    ...(typeof input.productUrl === "string" ? { productUrl: input.productUrl } : {}),
  });

  return {
    goodsNumber: product.goodsNumber,
    source: product.source,
    ...(product.productUrl === undefined ? {} : { productUrl: product.productUrl }),
  };
};

const validateNormalizeProductInput = (input: unknown): OliveYoungValidationResult => {
  const objectInput = requireObjectInput("normalize-product", input);
  if (isValidationResult(objectInput)) {
    return objectInput;
  }

  const unknown = rejectUnknownParameters("normalize-product", objectInput, ["goodsNumber", "productUrl"]);
  if (unknown !== undefined) {
    return unknown;
  }

  const productFailure = validateProductFields("normalize-product", objectInput);
  if (productFailure !== undefined) {
    return productFailure;
  }

  return { ok: true, input: normalizeProductInput(objectInput) };
};

const validateFetchReviewsInput = (input: unknown): OliveYoungValidationResult => {
  const objectInput = requireObjectInput("fetch-reviews", input);
  if (isValidationResult(objectInput)) {
    return objectInput;
  }

  const unknown = rejectUnknownParameters("fetch-reviews", objectInput, [
    "goodsNumber",
    "productUrl",
    "count",
    "size",
    "sortType",
    "reviewType",
    "delayMs",
    "includeRaw",
  ]);
  if (unknown !== undefined) {
    return unknown;
  }

  const validators = [
    validateProductFields("fetch-reviews", objectInput),
    integerInRange("fetch-reviews", objectInput, "count", 1, 1000),
    integerInRange("fetch-reviews", objectInput, "size", 1, 100),
    integerInRange("fetch-reviews", objectInput, "delayMs", 0, 10000),
    optionalString("fetch-reviews", objectInput, "sortType"),
    optionalString("fetch-reviews", objectInput, "reviewType"),
    optionalBoolean("fetch-reviews", objectInput, "includeRaw"),
  ];
  const failure = validators.find((result) => result !== undefined);
  if (failure !== undefined) {
    return failure;
  }

  const product = normalizeProductInput(objectInput);
  return {
    ok: true,
    input: {
      goodsNumber: product.goodsNumber,
      productSource: product.source,
      ...(product.productUrl === undefined ? {} : { productUrl: product.productUrl }),
      count: objectInput.count ?? 50,
      size: objectInput.size ?? 20,
      sortType: objectInput.sortType ?? "DATETIME_DESC",
      reviewType: objectInput.reviewType ?? "ALL",
      delayMs: objectInput.delayMs ?? 250,
      includeRaw: objectInput.includeRaw ?? false,
    },
  };
};

const validateInput = (name: string, input: unknown): OliveYoungValidationResult => {
  if (!isOperationName(name)) {
    return validationFailure({
      code: "invalid_request",
      message: `${name} is not a known Olive Young reviews operation.`,
      expected: `One of: ${oliveYoungOperationNames.join(", ")}.`,
      actual: safeActual(name),
      exampleInput: { operationName: "fetch-reviews", input: operationSpecByName.get("fetch-reviews")?.examples[0] },
      recoveryAction: { kind: "inspect_tool_help" },
      recoveryHint: "Run `oyreviews --help` or call toolset.help() to inspect available operations.",
    });
  }

  return name === "normalize-product"
    ? validateNormalizeProductInput(input)
    : validateFetchReviewsInput(input);
};

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const getAlreadyValidatedExecutionInput = (
  name: string,
  input: Record<string, unknown>,
): Record<string, unknown> | undefined => {
  if (name === "normalize-product") {
    return typeof input.goodsNumber === "string" &&
      isOliveYoungGoodsNumber(input.goodsNumber) &&
      (input.source === "goodsNumber" || input.source === "productUrl")
      ? input
      : undefined;
  }

  if (name !== "fetch-reviews") {
    return undefined;
  }

  return typeof input.goodsNumber === "string" &&
    isOliveYoungGoodsNumber(input.goodsNumber) &&
    typeof input.count === "number" &&
    typeof input.size === "number" &&
    typeof input.sortType === "string" &&
    typeof input.reviewType === "string" &&
    typeof input.delayMs === "number" &&
    typeof input.includeRaw === "boolean"
    ? input
    : undefined;
};

const serializeError = (error: unknown): OliveYoungSerializedError => {
  if (error instanceof OliveYoungToolsetValidationError) {
    return {
      name: error.name,
      message: error.message,
      code: error.code,
      operationName: error.operationName,
      parameter: error.parameter,
      reason: error.reason,
      expected: error.expected,
      actual: error.actual,
      exampleInput: error.exampleInput,
      recoverable: error.recoverable,
      retryable: error.retryable,
      recoveryHint: error.recoveryHint,
      recoveryAction: error.recoveryAction,
    };
  }

  if (error instanceof OliveYoungSourceError) {
    return {
      name: error.name,
      message: error.message,
      code: error.code,
      retryable: error.retryable,
      recoverable: error.recoverable,
      sourceUrl: error.sourceUrl,
      recoveryHint: error.recoveryHint,
      status: error.status,
      contentType: error.contentType,
    };
  }

  if (error instanceof DOMException && error.name === "AbortError") {
    return {
      name: "AbortError",
      message: "Operation aborted.",
      code: "aborted",
      retryable: true,
      recoverable: true,
      recoveryHint: "Retry the operation if cancellation was unintended.",
    };
  }

  if (error instanceof Error) {
    return { name: error.name, message: error.message, code: "unexpected_error", retryable: false, recoverable: false };
  }

  return { name: "NonErrorThrown", message: String(error), code: "unexpected_error", retryable: false, recoverable: false };
};

export const createOliveYoungReviewsToolset = (): OliveYoungToolset => {
  const toolset: OliveYoungToolset = {
    id: "oliveyoung-reviews",
    label: "Olive Young Reviews",
    description: "Fetches structured Olive Young product review data from the observed cursor JSON API.",
    help: () => ({
      id: "oliveyoung-reviews",
      label: toolset.label,
      description: toolset.description,
      usage:
        "Use normalize-product to validate a product identifier without network access. Use fetch-reviews with goodsNumber or productUrl to retrieve normalized review rows.",
      operations: summaries,
      limitations: operationSpecByName.get("fetch-reviews")?.limitations ?? [],
    }),
    listOperations: () => summaries,
    getOperation: (name: string) => operationSpecByName.get(name as OliveYoungOperationName),
    getCommandHelp: (name: string) => operationSpecByName.get(name as OliveYoungOperationName),
    validateInput,
    execute: async (name, input, context) => {
      const validation = validateInput(name, input);
      let operationInput: Record<string, unknown>;
      if (validation.ok) {
        operationInput = validation.input;
      } else {
        const alreadyValidatedInput = getAlreadyValidatedExecutionInput(name, input);
        if (alreadyValidatedInput === undefined) {
          throw new OliveYoungToolsetValidationError(validation.error);
        }
        operationInput = alreadyValidatedInput;
      }

      if (name === "normalize-product") {
        return {
          goodsNumber: operationInput.goodsNumber,
          source: operationInput.source,
          ...(operationInput.productUrl === undefined ? {} : { productUrl: operationInput.productUrl }),
          references: [
            {
              label: "Olive Young product page",
              url: `https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=${encodeURIComponent(String(operationInput.goodsNumber))}`,
            },
          ],
          warnings: [],
        };
      }

      if (context?.signal?.aborted) {
        throw new DOMException("Operation aborted.", "AbortError");
      }

      const client = new OliveYoungReviewsClient();
      return client.fetchReviews({
        goodsNumber: String(operationInput.goodsNumber),
        count: Number(operationInput.count),
        size: Number(operationInput.size),
        sortType: String(operationInput.sortType),
        reviewType: String(operationInput.reviewType),
        delayMs: Number(operationInput.delayMs),
        includeRaw: operationInput.includeRaw === true,
        ...(context?.signal === undefined ? {} : { signal: context.signal }),
      });
    },
    serializeError,
  };

  return toolset;
};
