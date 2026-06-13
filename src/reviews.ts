export type OliveYoungRawReview = Record<string, unknown>;

export type OliveYoungNormalizedReview = {
  readonly reviewId: number;
  readonly date: string | null;
  readonly score: number | null;
  readonly nickname: string | null;
  readonly reviewerRank: number | null;
  readonly isTopReviewer: boolean;
  readonly isShutterbrity: boolean;
  readonly skinType: string | null;
  readonly skinTone: string | null;
  readonly skinTrouble: readonly string[];
  readonly optionName: string | null;
  readonly recommendCount: number | null;
  readonly usefulPoint: number | null;
  readonly hasPhoto: boolean;
  readonly photoCount: number;
  readonly isRepurchase: boolean;
  readonly isMonthUseReview: boolean;
  readonly isMonthOverReview: boolean;
  readonly reviewType: string | null;
  readonly content: string;
};

const asRecord = (value: unknown): Record<string, unknown> | undefined =>
  typeof value === "object" && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : undefined;

const asNumber = (value: unknown): number | null =>
  typeof value === "number" && Number.isFinite(value) ? value : null;

const asString = (value: unknown): string | null =>
  typeof value === "string" ? value : null;

const asBoolean = (value: unknown): boolean => value === true;

const asStringArray = (value: unknown): readonly string[] =>
  Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];

const toDateOnly = (value: unknown): string | null => {
  if (typeof value !== "string" || value.trim() === "") {
    return null;
  }

  const trimmed = value.trim();
  const dateOnly = trimmed.match(/^\d{4}-\d{2}-\d{2}/)?.[0];
  if (dateOnly !== undefined) {
    return dateOnly;
  }

  const parsed = new Date(trimmed);
  return Number.isNaN(parsed.getTime()) ? trimmed : parsed.toISOString().slice(0, 10);
};

export const normalizeReview = (review: OliveYoungRawReview): OliveYoungNormalizedReview => {
  const goodsDto = asRecord(review.goodsDto) ?? {};
  const profileDto = asRecord(review.profileDto) ?? {};
  const photoReviewList = Array.isArray(review.photoReviewList) ? review.photoReviewList : [];
  const reviewId = asNumber(review.reviewId);

  if (reviewId === null) {
    throw new Error("Review is missing numeric reviewId.");
  }

  return {
    reviewId,
    date: toDateOnly(review.createdDateTime),
    score: asNumber(review.reviewScore),
    nickname: asString(profileDto.memberNickname),
    reviewerRank: asNumber(profileDto.reviewerRank),
    isTopReviewer: asBoolean(profileDto.isTopReviewer),
    isShutterbrity: asBoolean(profileDto.isShutterbrity),
    skinType: asString(profileDto.skinType),
    skinTone: asString(profileDto.skinTone),
    skinTrouble: asStringArray(profileDto.skinTrouble),
    optionName: asString(goodsDto.optionName),
    recommendCount: asNumber(review.recommendCount),
    usefulPoint: asNumber(review.usefulPoint),
    hasPhoto: asBoolean(review.hasPhoto),
    photoCount: photoReviewList.length,
    isRepurchase: asBoolean(review.isRepurchase),
    isMonthUseReview: asBoolean(review.isMonthUseReview),
    isMonthOverReview: asBoolean(review.isMonthOverReview),
    reviewType: asString(review.reviewType),
    content: asString(review.content) ?? "",
  };
};

export const reviewCsvColumns = [
  "reviewId",
  "date",
  "score",
  "nickname",
  "reviewerRank",
  "isTopReviewer",
  "isShutterbrity",
  "skinType",
  "skinTone",
  "skinTrouble",
  "optionName",
  "recommendCount",
  "usefulPoint",
  "hasPhoto",
  "photoCount",
  "isRepurchase",
  "reviewType",
  "content",
] as const;

const csvCell = (value: unknown): string => {
  const text = Array.isArray(value)
    ? value.join(";")
    : value === null || value === undefined
      ? ""
      : String(value);

  return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
};

export const reviewsToCsv = (reviews: readonly OliveYoungNormalizedReview[]): string => {
  const rows = [
    reviewCsvColumns.join(","),
    ...reviews.map((review) =>
      reviewCsvColumns
        .map((column) => csvCell(review[column]))
        .join(","),
    ),
  ];

  return `\uFEFF${rows.join("\r\n")}\r\n`;
};
