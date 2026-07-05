"use client";

/**
 * next-intl scaffold (V1.1 §6.4, E8-T01), zh/en first without URL-locale
 * routing: messages are bundled and the locale is a client preference
 * (persisted), so useTranslations() works app-wide. tl/id are added in
 * E8-T09. This deliberately avoids [locale] path segments so the existing
 * admin routes keep their URLs unchanged.
 */

import { NextIntlClientProvider } from "next-intl";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

import en from "@/messages/en.json";
import id from "@/messages/id.json";
import tl from "@/messages/tl.json";
import zh from "@/messages/zh.json";

export const LOCALES = ["zh", "en", "tl", "id"] as const;
export type Locale = (typeof LOCALES)[number];
const DEFAULT_LOCALE: Locale = "zh";
const STORAGE_KEY = "ui_locale";

const MESSAGES = { zh, en, tl, id } as const;

const LocaleContext = createContext<{ locale: Locale; setLocale: (l: Locale) => void }>({
  locale: DEFAULT_LOCALE,
  setLocale: () => {},
});

export function useLocale() {
  return useContext(LocaleContext);
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [locale, setLocaleState] = useState<Locale>(DEFAULT_LOCALE);

  useEffect(() => {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (stored && (LOCALES as readonly string[]).includes(stored)) setLocaleState(stored as Locale);
  }, []);

  const setLocale = useCallback((next: Locale) => {
    setLocaleState(next);
    window.localStorage.setItem(STORAGE_KEY, next);
  }, []);

  return (
    <LocaleContext.Provider value={{ locale, setLocale }}>
      <NextIntlClientProvider locale={locale} messages={MESSAGES[locale]} timeZone="Asia/Singapore">
        {children}
      </NextIntlClientProvider>
    </LocaleContext.Provider>
  );
}
