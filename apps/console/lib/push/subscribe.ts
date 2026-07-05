import type { CommApi } from "@/lib/comm/api";

/**
 * Web Push subscription (V1.1 §6.4, E8-T08). Authorization happens on the
 * settings page; here we subscribe via the Service Worker's PushManager and
 * register the subscription server-side, or revoke it. Push types are the
 * closed SSE enum (whitelist). The registration/PushManager are typed loosely
 * so the flow is unit-testable without a real Service Worker.
 */

export interface PushManagerLike {
  subscribe(options: {
    userVisibleOnly: boolean;
    applicationServerKey: Uint8Array;
  }): Promise<{ toJSON(): { endpoint?: string; keys?: { p256dh?: string; auth?: string } } }>;
  getSubscription(): Promise<{ unsubscribe(): Promise<boolean> } | null>;
}

export interface RegistrationLike {
  pushManager: PushManagerLike;
}

export function urlBase64ToUint8Array(base64: string): Uint8Array {
  const padding = "=".repeat((4 - (base64.length % 4)) % 4);
  const normalized = (base64 + padding).replace(/-/g, "+").replace(/_/g, "/");
  const raw = atob(normalized);
  const output = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i += 1) output[i] = raw.charCodeAt(i);
  return output;
}

export async function subscribeToPush(
  registration: RegistrationLike,
  vapidPublicKey: string,
  api: CommApi,
): Promise<string> {
  const subscription = await registration.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: urlBase64ToUint8Array(vapidPublicKey),
  });
  const json = subscription.toJSON();
  const { id } = await api.createPushSubscription({
    endpoint: json.endpoint ?? "",
    keys: { p256dh: json.keys?.p256dh ?? "", auth: json.keys?.auth ?? "" },
    ua: typeof navigator !== "undefined" ? navigator.userAgent : undefined,
  });
  return id;
}

export async function unsubscribeFromPush(
  registration: RegistrationLike,
  subscriptionId: string,
  api: CommApi,
): Promise<void> {
  const existing = await registration.pushManager.getSubscription();
  if (existing) await existing.unsubscribe();
  await api.deletePushSubscription(subscriptionId);
}
