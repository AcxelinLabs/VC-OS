import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("@/lib/auth", () => ({ getAccessToken: vi.fn(async () => "token-123") }));

import { ApiError, describeError, request } from "./api";

afterEach(() => vi.unstubAllGlobals());

describe("request", () => {
  it("sends the user's bearer token to the owning service's proxy prefix", async () => {
    const fetchMock = vi.fn(async () => new Response(JSON.stringify([{ id: 1 }]), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(request("approval", "/v1/queue?status=pending")).resolves.toEqual([{ id: 1 }]);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/svc/approval/v1/queue?status=pending");
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer token-123");
  });

  it("turns error responses into ApiError with the service's detail", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "Content was blocked" }), { status: 422 })));
    const err = (await request("memo", "/v1/memos", { method: "POST", body: "{}" }).catch((e) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(422);
    expect(describeError(err)).toBe("Content was blocked");
  });
});

describe("describeError", () => {
  it("gives a user-facing sentence and never raw 5xx text", () => {
    expect(describeError(new ApiError(403, "x"))).toMatch(/permission/);
    expect(describeError(new ApiError(409, "x"))).toMatch(/already decided/);
    expect(describeError(new ApiError(500, "Traceback (most recent call last)"))).toBe("The request failed (HTTP 500). Please retry.");
    expect(describeError(new TypeError("Failed to fetch"))).toMatch(/could not be reached/);
  });
});
