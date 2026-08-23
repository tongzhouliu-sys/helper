"use client";

import type { ButtonHTMLAttributes } from "react";
import styles from "./button.module.css";

export type ButtonVariant = "primary" | "secondary" | "danger" | "ghost";

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
};

const VARIANT_CLASS: Record<ButtonVariant, string> = {
  primary: styles.primary,
  secondary: styles.secondary,
  danger: styles.danger,
  ghost: styles.ghost,
};

/**
 * 统一按钮：主/次/危险/幽灵四级，全站动作名与样式一致。
 * 焦点环走 globals.css 的 :focus-visible，动效尊重 reduced-motion（globals 全局关闭）。
 */
export function Button({ variant = "secondary", className, ...rest }: ButtonProps) {
  return (
    <button
      className={[styles.button, VARIANT_CLASS[variant], className].filter(Boolean).join(" ")}
      {...rest}
    />
  );
}
