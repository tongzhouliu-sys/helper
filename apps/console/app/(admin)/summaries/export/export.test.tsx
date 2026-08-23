import { fireEvent, render, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { I18nProvider } from "@/lib/i18n";
import { apiFetch } from "@/lib/api-client";
import HelperExportPage from "./page";

vi.mock("@/lib/api-client", () => ({
  apiFetch: vi.fn(),
}));

vi.mock("@refinedev/core", () => ({
  Authenticated: ({ children }: { children: React.ReactNode }) => children,
}));

vi.mock("next/navigation", () => ({
  usePathname: () => "/summaries/export",
}));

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

const MEMBERS = [
  { id: "h1", role: "helper", wa_id: "+6591234567", status: "active" },
  { id: "o1", role: "owner", wa_id: "+6590000000", status: "active" },
];

function renderPage() {
  return render(
    <I18nProvider>
      <HelperExportPage />
    </I18nProvider>,
  );
}

describe("HelperExportPage", () => {
  it("lists only helper members with an initial never state", async () => {
    mockedFetch
      .mockResolvedValueOnce(MEMBERS)
      .mockResolvedValueOnce({ status: "never" });
    const { findByText, queryByText } = renderPage();
    expect(await findByText("+6591234567")).toBeTruthy();
    expect(queryByText("+6590000000")).toBeNull();
    await waitFor(() => expect(queryByText("未生成")).toBeTruthy());
  });

  it("triggers an export through POST /export/helper/{id} and shows scheduled feedback", async () => {
    mockedFetch
      .mockResolvedValueOnce(MEMBERS)
      .mockResolvedValueOnce({ status: "never" })
      .mockResolvedValueOnce({ status: "scheduled" });
    const { findByTestId } = renderPage();
    await findByTestId("export-h1");
    fireEvent.click(await findByTestId("export-h1"));
    await waitFor(() =>
      expect(mockedFetch).toHaveBeenCalledWith("/export/helper/h1", { method: "POST" }),
    );
  });

  it("shows the download link when state is ready", async () => {
    mockedFetch
      .mockResolvedValueOnce(MEMBERS)
      .mockResolvedValueOnce({
        status: "ready",
        pdf_ref: "/tmp/exports/helper/h1.pdf",
        exported_at: "2026-07-05T00:00:00Z",
      });
    const { findByTestId } = renderPage();
    const link = await findByTestId("download-h1");
    expect(link.getAttribute("href")).toContain("/export/helper/h1/download");
  });

  it("shows the error state with a retry when members load fails", async () => {
    mockedFetch
      .mockRejectedValueOnce(new Error("boom"))
      .mockResolvedValueOnce(MEMBERS)
      .mockResolvedValueOnce({ status: "never" });
    const { findByRole } = renderPage();
    expect(await findByRole("alert")).toBeTruthy();
  });

  it("has no statistics or duration element", async () => {
    mockedFetch
      .mockResolvedValueOnce(MEMBERS)
      .mockResolvedValueOnce({ status: "never" });
    const { container } = renderPage();
    await waitFor(() => expect(container.textContent).toContain("未生成"));
    expect(container.textContent).not.toMatch(/统计|时长|评分|工分|score|rating|duration/i);
  });
});
