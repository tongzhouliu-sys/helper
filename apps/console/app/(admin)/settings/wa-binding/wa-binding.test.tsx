import { fireEvent, render, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { I18nProvider } from "@/lib/i18n";
import { apiFetch } from "@/lib/api-client";
import WaBindingPage from "./page";

vi.mock("@/lib/api-client", () => ({
  apiFetch: vi.fn(),
}));

vi.mock("@refinedev/core", () => ({
  Authenticated: ({ children }: { children: React.ReactNode }) => children,
}));

vi.mock("next/navigation", () => ({
  usePathname: () => "/settings/wa-binding",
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

const ME_UNBOUND = {
  member_id: "m1",
  space_id: "s1",
  role: "owner",
  preferred_language: "zh",
  wa_bound: false,
};

function renderPage() {
  return render(
    <I18nProvider>
      <WaBindingPage />
    </I18nProvider>,
  );
}

describe("WaBindingPage", () => {
  it("shows the not-bound status when /me reports wa_bound=false", async () => {
    mockedFetch.mockResolvedValueOnce(ME_UNBOUND);
    const { findByText } = renderPage();
    expect(await findByText("未绑定")).toBeTruthy();
    expect(await findByText("发送验证码")).toBeTruthy();
  });

  it("shows the bound status and hides the form when wa_bound=true", async () => {
    mockedFetch.mockResolvedValueOnce({ ...ME_UNBOUND, wa_bound: true });
    const { findByText, queryByTestId } = renderPage();
    expect(await findByText("已绑定")).toBeTruthy();
    expect(queryByTestId("wa-phone")).toBeNull();
  });

  it("walks the two-step binding flow: request OTP then confirm", async () => {
    mockedFetch
      .mockResolvedValueOnce(ME_UNBOUND)
      .mockResolvedValueOnce({ status: "otp_sent" })
      .mockResolvedValueOnce({ status: "bound" });
    const { findByTestId, findByText } = renderPage();
    await findByTestId("wa-phone");
    fireEvent.change(await findByTestId("wa-phone"), { target: { value: "+6591234567" } });
    fireEvent.click(await findByTestId("wa-send-code"));
    await waitFor(() =>
      expect(mockedFetch).toHaveBeenCalledWith("/auth/wa-binding/request", {
        method: "POST",
        body: JSON.stringify({ wa_id: "+6591234567" }),
      }),
    );
    const code = await findByTestId("wa-code");
    fireEvent.change(code, { target: { value: "123456" } });
    fireEvent.click(await findByTestId("wa-confirm"));
    await waitFor(() =>
      expect(mockedFetch).toHaveBeenCalledWith("/auth/wa-binding/confirm", {
        method: "POST",
        body: JSON.stringify({ wa_id: "+6591234567", code: "123456" }),
      }),
    );
    expect(await findByText("绑定成功！")).toBeTruthy();
  });

  it("renders the back-to-console entry", async () => {
    mockedFetch.mockResolvedValueOnce(ME_UNBOUND);
    const { findByText } = renderPage();
    expect(await findByText("← 返回控制台")).toBeTruthy();
  });

  it("has no statistics or duration element", async () => {
    mockedFetch.mockResolvedValueOnce(ME_UNBOUND);
    const { container } = renderPage();
    await waitFor(() => expect(container.textContent).toContain("未绑定"));
    expect(container.textContent).not.toMatch(/统计|时长|评分|工分|score|rating|duration/i);
  });
});
