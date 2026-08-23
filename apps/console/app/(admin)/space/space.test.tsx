import { fireEvent, render, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { I18nProvider } from "@/lib/i18n";
import { apiFetch } from "@/lib/api-client";
import SpacePage from "./page";

vi.mock("@/lib/api-client", () => ({
  apiFetch: vi.fn(),
}));

// ConsoleShell wraps in Refine's <Authenticated>; stub it so the form renders
// in isolation without a QueryClientProvider.
vi.mock("@refinedev/core", () => ({
  Authenticated: ({ children }: { children: React.ReactNode }) => children,
}));

vi.mock("next/navigation", () => ({
  usePathname: () => "/space",
}));

// jsdom does not provide window.localStorage here; stub it for I18nProvider.
const storage = new Map<string, string>();
Object.defineProperty(window, "localStorage", {
  value: {
    getItem: (k: string) => storage.get(k) ?? null,
    setItem: (k: string, v: string) => void storage.set(k, v),
    removeItem: (k: string) => void storage.delete(k),
  },
  configurable: true,
});

const mockedFetch = vi.mocked(apiFetch);

function renderPage() {
  return render(
    <I18nProvider>
      <SpacePage />
    </I18nProvider>,
  );
}

describe("SpacePage", () => {
  it("loads and renders the space language config", async () => {
    mockedFetch.mockResolvedValueOnce({
      id: "s1",
      canonical_language: "zh",
      language_set: ["zh", "en"],
      config: {},
    });
    const { findByTestId } = renderPage();
    const select = await findByTestId("canonical-language");
    expect((select as HTMLSelectElement).value).toBe("zh");
    const zh = await findByTestId("lang-zh");
    const en = await findByTestId("lang-en");
    const tl = await findByTestId("lang-tl");
    expect(zh).toHaveProperty("checked", true);
    expect(en).toHaveProperty("checked", true);
    expect(tl).toHaveProperty("checked", false);
  });

  it("saves edited config through PATCH /space and reports success", async () => {
    mockedFetch
      .mockResolvedValueOnce({
        id: "s1",
        canonical_language: "zh",
        language_set: ["zh", "en"],
        config: {},
      })
      .mockResolvedValueOnce({
        id: "s1",
        canonical_language: "zh",
        language_set: ["zh", "tl"],
        config: {},
      });
    const { findByTestId } = renderPage();
    await findByTestId("canonical-language");
    fireEvent.click(await findByTestId("lang-tl"));
    fireEvent.click(await findByTestId("save-space"));
    await waitFor(() =>
      expect(mockedFetch).toHaveBeenCalledWith("/space", {
        method: "PATCH",
        body: JSON.stringify({ canonical_language: "zh", language_set: ["zh", "en", "tl"] }),
      }),
    );
    expect((await findByTestId("save-feedback")).textContent).toBe("已保存。");
  });

  it("shows the error state when load fails", async () => {
    mockedFetch.mockRejectedValueOnce(new Error("boom"));
    const { findByRole } = renderPage();
    expect(await findByRole("alert")).toBeTruthy();
  });
});
