#!/usr/bin/env node
import { writeFile } from "node:fs/promises";

import { reviewsToCsv } from "./reviews.ts";
import {
  createOliveYoungReviewsToolset,
  OliveYoungToolsetValidationError,
  type OliveYoungOperationName,
  type OliveYoungSerializedError,
  type OliveYoungValidationFailure,
} from "./toolset.ts";

type CliEnvelope = {
  readonly ok: boolean;
  readonly command: string;
  readonly input?: Record<string, unknown>;
  readonly result?: unknown;
  readonly error?: OliveYoungSerializedError;
  readonly metadata: Record<string, unknown>;
  readonly references?: unknown;
  readonly warnings: readonly string[];
};

type ParsedCommand = {
  readonly command: string | undefined;
  readonly input: Record<string, unknown>;
  readonly cli: {
    readonly pretty: boolean;
    readonly help: boolean;
    readonly out?: string;
    readonly format: "json" | "csv";
  };
};

const toolset = createOliveYoungReviewsToolset();

const rootHelp = `Olive Young Reviews CLI

Usage:
  oyreviews --help
  oyreviews normalize-product --goods-number A000000239676 [--pretty]
  oyreviews normalize-product --product-url <url> [--pretty]
  oyreviews fetch-reviews --goods-number A000000239676 [--count 50] [--out reviews.json] [--pretty]
  oyreviews fetch-reviews --product-url <url> --format csv --out reviews.csv

Commands:
  normalize-product   Validate a goodsNumber or extract it from a product URL without network access.
  fetch-reviews       Warm up an Olive Young session and fetch cursor-paginated reviews.

Output:
  Commands print exactly one JSON response object to stdout on success and failure.
  Use --pretty for indented JSON. Use --format csv with --out to write Excel-friendly UTF-8-BOM CSV.

Cautions:
  The review endpoint is session-gated by Olive Young cookies. If fetch-reviews returns non-JSON or HTTP errors, retry with lower volume or use the browser/TLS-fingerprint fallback described in handoff.md.
`;

const commandHelp = (command: OliveYoungOperationName): string => {
  const spec = toolset.getCommandHelp(command);
  if (spec === undefined) {
    return rootHelp;
  }

  const options = command === "normalize-product"
    ? `Options:
  --goods-number <id>       Olive Young goodsNo value, e.g. A000000239676.
  --product-url <url>       Product detail URL containing goodsNo=... .
  --pretty                  Pretty-print the JSON response envelope.
  -h, --help                Display this help.
`
    : `Options:
  --goods-number <id>       Olive Young goodsNo value, e.g. A000000239676.
  --product-url <url>       Product detail URL containing goodsNo=... .
  --count <n>               Maximum deduplicated reviews to return (1..1000, default 50).
  --size <n>                Cursor page size (1..100, default 20; 20 is verified).
  --sort-type <value>       Olive Young sort type (default DATETIME_DESC; only DATETIME_DESC is verified).
  --review-type <value>     Olive Young review filter (default ALL; only ALL is verified).
  --delay-ms <n>            Delay between cursor pages (0..10000, default 250).
  --include-raw             Include raw source review objects in the JSON result.
  --format <json|csv>       Write JSON or CSV when --out is provided (default json). CSV requires --out.
  --out <path>              Write result data to a file; stdout remains a JSON envelope.
  --pretty                  Pretty-print the JSON response envelope.
  -h, --help                Display this help.
`;

  return `${spec.label}

${spec.description}

Usage:
  oyreviews ${command} ${command === "normalize-product" ? "--goods-number A000000239676" : "--goods-number A000000239676 --count 50"}

${options}
Examples:
${spec.examples.map((example) => `  ${JSON.stringify(example)}`).join("\n")}

Result:
  ${spec.resultSummary}

Limitations:
${spec.limitations.map((item) => `  - ${item}`).join("\n")}
`;
};

const flagToKey = (flag: string): string =>
  flag.replace(/^--/, "").replace(/-([a-z])/g, (_match, letter: string) => letter.toUpperCase());

const parseIntegerFlag = (name: string, value: string): number => {
  const parsed = Number(value);
  if (!Number.isInteger(parsed)) {
    throw new Error(`${name} must be an integer.`);
  }
  return parsed;
};

const parseArgv = (argv: readonly string[]): ParsedCommand => {
  const [, , commandCandidate, ...rest] = argv;
  const command = commandCandidate?.startsWith("-") ? undefined : commandCandidate;
  const input: Record<string, unknown> = {};
  let pretty = false;
  let help = command === undefined;
  let out: string | undefined;
  let format: "json" | "csv" = "json";

  const args = commandCandidate?.startsWith("-") ? [commandCandidate, ...rest] : rest;
  for (let index = 0; index < args.length; index += 1) {
    const arg = args[index];
    if (arg === undefined) {
      continue;
    }

    if (arg === "-h" || arg === "--help") {
      help = true;
      continue;
    }

    if (arg === "--pretty") {
      pretty = true;
      continue;
    }

    if (arg === "--include-raw") {
      input.includeRaw = true;
      continue;
    }

    if (!arg.startsWith("--")) {
      throw new Error(`Unexpected positional argument: ${arg}`);
    }

    const value = args[index + 1];
    if (value === undefined || value.startsWith("--")) {
      throw new Error(`${arg} requires a value.`);
    }
    index += 1;

    switch (arg) {
      case "--goods-number":
      case "--product-url":
      case "--sort-type":
      case "--review-type":
        input[flagToKey(arg)] = value;
        break;
      case "--count":
      case "--size":
      case "--delay-ms":
        input[flagToKey(arg)] = parseIntegerFlag(arg, value);
        break;
      case "--out":
        out = value;
        break;
      case "--format":
        if (value !== "json" && value !== "csv") {
          throw new Error("--format must be json or csv.");
        }
        format = value;
        break;
      default:
        input[flagToKey(arg)] = value;
        break;
    }
  }

  return { command, input, cli: { pretty, help, ...(out === undefined ? {} : { out }), format } };
};

const printJson = (envelope: CliEnvelope, pretty: boolean): void => {
  console.log(JSON.stringify(envelope, undefined, pretty ? 2 : undefined));
};

const validationErrorFromCliParse = (message: string): OliveYoungSerializedError => ({
  name: "CliParseError",
  message,
  code: "invalid_request",
  recoverable: true,
  retryable: false,
  recoveryHint: "Run `oyreviews --help` or command-level help and retry with supported flags.",
  recoveryAction: { kind: "inspect_tool_help" },
});

const validationErrorFromFailure = (failure: OliveYoungValidationFailure): OliveYoungSerializedError =>
  toolset.serializeError(new OliveYoungToolsetValidationError(failure));

const failureEnvelope = (
  command: string,
  error: OliveYoungSerializedError,
  pretty: boolean,
): void => {
  printJson(
    {
      ok: false,
      command,
      error,
      metadata: { source: "cli" },
      warnings: [],
    },
    pretty,
  );
};

const commandNameForHelp = (command: string | undefined): OliveYoungOperationName | undefined =>
  command === "normalize-product" || command === "fetch-reviews" ? command : undefined;

const run = async (): Promise<number> => {
  let parsed: ParsedCommand;
  try {
    parsed = parseArgv(process.argv);
  } catch (error) {
    failureEnvelope("unknown", validationErrorFromCliParse(error instanceof Error ? error.message : String(error)), false);
    return 2;
  }

  const commandHelpName = commandNameForHelp(parsed.command);
  if (parsed.cli.help) {
    console.log(commandHelpName === undefined ? rootHelp : commandHelp(commandHelpName));
    return 0;
  }

  if (commandHelpName === undefined) {
    failureEnvelope(
      parsed.command ?? "unknown",
      {
        name: "UnknownCommandError",
        message: `${parsed.command ?? "<missing>"} is not a known command.`,
        code: "invalid_request",
        recoverable: true,
        retryable: false,
        recoveryHint: "Run `oyreviews --help` to inspect available commands.",
        recoveryAction: { kind: "inspect_tool_help" },
      },
      parsed.cli.pretty,
    );
    return 2;
  }

  if (parsed.cli.format === "csv" && commandHelpName !== "fetch-reviews") {
    failureEnvelope(commandHelpName, validationErrorFromCliParse("--format csv is only supported by fetch-reviews."), parsed.cli.pretty);
    return 2;
  }

  if (parsed.cli.format === "csv" && parsed.cli.out === undefined) {
    failureEnvelope(commandHelpName, validationErrorFromCliParse("--format csv requires --out so stdout can remain a JSON envelope."), parsed.cli.pretty);
    return 2;
  }

  const validation = toolset.validateInput(commandHelpName, parsed.input);
  if (!validation.ok) {
    failureEnvelope(commandHelpName, validationErrorFromFailure(validation.error), parsed.cli.pretty);
    return 2;
  }

  try {
    const result = await toolset.execute(commandHelpName, parsed.input);
    const outputMetadata: Record<string, unknown> = { source: "cli" };
    let responseResult: unknown = result;

    if (parsed.cli.out !== undefined) {
      if (parsed.cli.format === "csv") {
        const maybeReviews = result as { readonly reviews?: unknown };
        if (!Array.isArray(maybeReviews.reviews)) {
          throw new Error("fetch-reviews did not return a reviews array for CSV export.");
        }
        await writeFile(parsed.cli.out, reviewsToCsv(maybeReviews.reviews), "utf8");
        outputMetadata.outputFile = parsed.cli.out;
        outputMetadata.outputFormat = "csv";
        responseResult = {
          goodsNumber: (result as { readonly goodsNumber?: unknown }).goodsNumber,
          reviewCount: maybeReviews.reviews.length,
        };
      } else {
        await writeFile(parsed.cli.out, JSON.stringify(result, undefined, 2), "utf8");
        outputMetadata.outputFile = parsed.cli.out;
        outputMetadata.outputFormat = "json";
      }
    }

    printJson(
      {
        ok: true,
        command: commandHelpName,
        input: validation.input,
        result: responseResult,
        metadata: outputMetadata,
        warnings: [],
      },
      parsed.cli.pretty,
    );
    return 0;
  } catch (error) {
    failureEnvelope(commandHelpName, toolset.serializeError(error), parsed.cli.pretty);
    return 1;
  }
};

void run().then((code) => {
  process.exitCode = code;
});
