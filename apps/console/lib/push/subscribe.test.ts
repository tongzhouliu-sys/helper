import { describe, expect, it, vi } from "vitest";

import type { CommApi } from "@/lib/comm/api";
import { subscribeToPush, unsubscribeFromPush, urlBase64ToUint8Array, type RegistrationLike } from "./subscribe";

describe("web push subscription", () => {
  it("subscribes and registers the subscription server-side", async () => {
    const subscription = {
      toJSON: () => ({ endpoint: "https://push/abc", keys: { p256dh: "p", auth: "a" } }),
    };
    const registration = {
      pushManager: {
        subscribe: vi.fn().mockResolvedValue(subscription),
        getSubscription: vi.fn(),
      },
    } as unknown as RegistrationLike;
    const api = { createPushSubscription: vi.fn().mockResolvedValue({ id: "s1" }) } as unknown as CommApi;

    const id = await subscribeToPush(registration, "QUp1", api);

    expect(id).toBe("s1");
    expect(api.createPushSubscription).toHaveBeenCalledWith(
      expect.objectContaining({ endpoint: "https://push/abc", keys: { p256dh: "p", auth: "a" } }),
    );
  });

  it("revoke unsubscribes locally and deletes the subscription server-side", async () => {
    const existing = { unsubscribe: vi.fn().mockResolvedValue(true) };
    const registration = {
      pushManager: { subscribe: vi.fn(), getSubscription: vi.fn().mockResolvedValue(existing) },
    } as unknown as RegistrationLike;
    const api = { deletePushSubscription: vi.fn().mockResolvedValue(undefined) } as unknown as CommApi;

    await unsubscribeFromPush(registration, "s1", api);

    expect(existing.unsubscribe).toHaveBeenCalledOnce();
    expect(api.deletePushSubscription).toHaveBeenCalledWith("s1");
  });

  it("decodes a base64url VAPID key", () => {
    expect(urlBase64ToUint8Array("QUJD")).toEqual(new Uint8Array([65, 66, 67]));
  });
});
