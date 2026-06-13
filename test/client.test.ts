import { describe, expect, test } from "bun:test";

import { OliveYoungReviewsClient } from "../src/client.ts";

describe("OliveYoungReviewsClient", () => {
  test("warms cookies, posts the cursor payload, deduplicates, and normalizes reviews", async () => {
    const requests: { readonly url: string; readonly init: RequestInit | undefined }[] = [];
    const fetchMock = (async (url: string | URL | Request, init?: RequestInit) => {
      requests.push({ url: String(url), init });

      if (String(url) === "https://www.oliveyoung.co.kr/") {
        return new Response("ok", {
          status: 200,
          headers: { "set-cookie": "RB_SSID=session-1; Path=/; HttpOnly" },
        });
      }

      expect(init?.method).toBe("POST");
      expect((init?.headers as Record<string, string>).Cookie).toContain("RB_SSID=session-1");
      expect(JSON.parse(String(init?.body))).toMatchObject({
        goodsNumber: "A000000239676",
        size: 20,
        sortType: "DATETIME_DESC",
        reviewType: "ALL",
        cursorId: null,
      });

      return Response.json({
        data: {
          goodsReviewList: [
            {
              reviewId: 1,
              content: "좋아요\r\n재구매합니다",
              reviewScore: 5,
              createdDateTime: "2026-06-13T10:20:30",
              reviewType: "OFFLINE",
              hasPhoto: true,
              photoReviewList: [{ url: "https://example.test/photo.jpg" }],
              isRepurchase: true,
              recommendCount: 2,
              usefulPoint: 88,
              goodsDto: { optionName: "트리트먼트 200ml 더블기획" },
              profileDto: {
                memberNickname: "torim****",
                reviewerRank: 464,
                isTopReviewer: true,
                isShutterbrity: false,
                skinType: "A03",
                skinTone: "B03",
                skinTrouble: ["C08", "C11"],
              },
            },
            { reviewId: 1, content: "duplicate" },
          ],
          hasNext: false,
          nextCursorId: null,
          nextCursorScore: null,
          nextCursorCount: null,
          loginRequired: false,
        },
      });
    }) as typeof fetch;

    const client = new OliveYoungReviewsClient({ fetch: fetchMock });
    const result = await client.fetchReviews({
      goodsNumber: "A000000239676",
      count: 10,
      size: 20,
      sortType: "DATETIME_DESC",
      reviewType: "ALL",
      delayMs: 0,
      includeRaw: false,
    });

    expect(requests).toHaveLength(2);
    expect(result.reviews).toEqual([
      {
        reviewId: 1,
        date: "2026-06-13",
        score: 5,
        nickname: "torim****",
        reviewerRank: 464,
        isTopReviewer: true,
        isShutterbrity: false,
        skinType: "A03",
        skinTone: "B03",
        skinTrouble: ["C08", "C11"],
        optionName: "트리트먼트 200ml 더블기획",
        recommendCount: 2,
        usefulPoint: 88,
        hasPhoto: true,
        photoCount: 1,
        isRepurchase: true,
        isMonthUseReview: false,
        isMonthOverReview: false,
        reviewType: "OFFLINE",
        content: "좋아요\r\n재구매합니다",
      },
    ]);
    expect(result.pagination.duplicateCount).toBe(1);
  });
});
