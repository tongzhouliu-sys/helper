"use client";

import { useEffect, useState } from "react";

import { commApi } from "@/lib/comm/api";
import { subscribeToPush, unsubscribeFromPush, type RegistrationLike } from "@/lib/push/subscribe";

const VAPID_PUBLIC_KEY = process.env.NEXT_PUBLIC_VAPID_PUBLIC_KEY ?? "";
const SUB_ID_KEY = "push_subscription_id";

/** Notification settings (V1.1 §6.4, E8-T08): authorize / revoke Web Push,
 * with an iOS "add to home screen" hint and a silent-degradation note — when
 * push is unavailable or unauthorized, delivery falls back to WhatsApp补达
 * (the unread escalation, RW3), so nothing is lost. */
export function PushSettings() {
  const [supported, setSupported] = useState(true);
  const [subscribed, setSubscribed] = useState(false);
  const [isIos, setIsIos] = useState(false);

  useEffect(() => {
    const ok =
      typeof window !== "undefined" &&
      "serviceWorker" in navigator &&
      "PushManager" in window &&
      Boolean(VAPID_PUBLIC_KEY);
    setSupported(ok);
    setSubscribed(Boolean(window.localStorage.getItem(SUB_ID_KEY)));
    setIsIos(/iphone|ipad|ipod/i.test(navigator.userAgent));
  }, []);

  const subscribe = async () => {
    const permission = await Notification.requestPermission();
    if (permission !== "granted") return;
    const registration = (await navigator.serviceWorker.ready) as unknown as RegistrationLike;
    const id = await subscribeToPush(registration, VAPID_PUBLIC_KEY, commApi);
    window.localStorage.setItem(SUB_ID_KEY, id);
    setSubscribed(true);
  };

  const revoke = async () => {
    const id = window.localStorage.getItem(SUB_ID_KEY);
    if (!id) return;
    const registration = (await navigator.serviceWorker.ready) as unknown as RegistrationLike;
    await unsubscribeFromPush(registration, id, commApi);
    window.localStorage.removeItem(SUB_ID_KEY);
    setSubscribed(false);
  };

  return (
    <div>
      <h2>通知</h2>
      {supported ? (
        subscribed ? (
          <button type="button" onClick={revoke}>
            关闭推送通知
          </button>
        ) : (
          <button type="button" onClick={subscribe}>
            开启推送通知
          </button>
        )
      ) : (
        <p role="note">
          此设备暂不支持推送——重要消息仍会通过 WhatsApp 补达（静默降级，不会遗漏）。
        </p>
      )}
      {isIos && (
        <p role="note">iOS 需先「添加到主屏幕」后才能接收推送。</p>
      )}
    </div>
  );
}
