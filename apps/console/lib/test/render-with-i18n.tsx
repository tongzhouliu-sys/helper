import { render, type RenderResult } from "@testing-library/react";
import type { ReactElement } from "react";

import { I18nProvider } from "@/lib/i18n";

// jsdom does not provide window.localStorage; stub it for I18nProvider.
const storage = new Map<string, string>();
Object.defineProperty(window, "localStorage", {
  value: {
    getItem: (k: string) => storage.get(k) ?? null,
    setItem: (k: string, v: string) => void storage.set(k, v),
    removeItem: (k: string) => void storage.delete(k),
  },
  configurable: true,
});

/** Render a component inside the app's I18nProvider so next-intl hooks
 * resolve with the zh default locale. Mirrors how (admin) tests render. */
export function renderWithI18n(ui: ReactElement): RenderResult {
  return render(<I18nProvider>{ui}</I18nProvider>);
}
