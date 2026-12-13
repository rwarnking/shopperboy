import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, request } from "../src/services/api";

describe("request", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("reports non-JSON gateway errors as ApiError with the HTTP status", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 502,
        json: async () => {
          throw new SyntaxError("Unexpected token <");
        },
      }),
    );
    const failure: unknown = await request("/auth/me").catch((error) => error);
    expect(failure).toBeInstanceOf(ApiError);
    expect(failure).toMatchObject({ status: 502, message: "The request failed." });
  });

  it("uses the server's error message when present", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 400,
        json: async () => ({ error: { message: "Invalid page." } }),
      }),
    );
    await expect(request("/catalog/items")).rejects.toMatchObject({
      status: 400,
      message: "Invalid page.",
    });
  });
});
