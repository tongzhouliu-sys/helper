import { fireEvent, render, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { I18nProvider } from "@/lib/i18n";
import { apiFetch } from "@/lib/api-client";
import { maskWaId } from "@/lib/mask";
import MembersPage from "./page";

vi.mock("@/lib/api-client", () => ({
  apiFetch: vi.fn(),
}));

vi.mock("@refinedev/core", () => ({
  Authenticated: ({ children }: { children: React.ReactNode }) => children,
}));

vi.mock("next/navigation", () => ({
  usePathname: () => "/members",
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
  {
    id: "m1",
    space_id: "s1",
    role: "owner",
    preferred_language: "zh",
    wa_id: "+6591234567",
    status: "active",
  },
  {
    id: "m2",
    space_id: "s1",
    role: "helper",
    preferred_language: "en",
    wa_id: "+6587654321",
    status: "invited",
  },
];

function renderPage() {
  return render(
    <I18nProvider>
      <MembersPage />
    </I18nProvider>,
  );
}

describe("maskWaId", () => {
  it("masks the middle of a WhatsApp number, keeping the last 4 digits", () => {
    expect(maskWaId("+6591234567")).toBe("+****4567");
    expect(maskWaId("91234567")).toBe("****4567");
    expect(maskWaId("123")).toBe("123");
  });
});

describe("MembersPage", () => {
  it("renders the member roster with masked phone and status pill", async () => {
    mockedFetch.mockResolvedValueOnce(MEMBERS);
    const { findByTestId, findByText } = renderPage();
    await findByTestId("members-table");
    expect((await findByTestId("member-phone-m1")).textContent).toBe("+****4567");
    expect((await findByTestId("member-phone-m2")).textContent).toBe("+****4321");
    expect(await findByText("已激活")).toBeTruthy();
    expect(await findByText("已邀请")).toBeTruthy();
  });

  it("invites a new member through POST /members", async () => {
    mockedFetch
      .mockResolvedValueOnce(MEMBERS)
      .mockResolvedValueOnce({ id: "m3", space_id: "s1", role: "helper", preferred_language: "en", wa_id: "+6512345678", status: "invited" });
    const { findByTestId } = renderPage();
    await findByTestId("members-table");
    const phone = await findByTestId("invite-phone");
    fireEvent.change(phone, { target: { value: "+6512345678" } });
    fireEvent.click(await findByTestId("invite-submit"));
    await waitFor(() =>
      expect(mockedFetch).toHaveBeenCalledWith("/members", {
        method: "POST",
        body: JSON.stringify({ role: "helper", preferred_language: "en", wa_id: "+6512345678" }),
      }),
    );
  });

  it("binds an invited member through POST /members/{id}/bind", async () => {
    mockedFetch
      .mockResolvedValueOnce(MEMBERS)
      .mockResolvedValueOnce({ ...MEMBERS[1], status: "active" });
    const { findByTestId } = renderPage();
    await findByTestId("members-table");
    fireEvent.click(await findByTestId("bind-m2"));
    await waitFor(() =>
      expect(mockedFetch).toHaveBeenCalledWith("/members/m2/bind", { method: "POST" }),
    );
  });

  it("has no score / duration element (G1)", async () => {
    mockedFetch.mockResolvedValueOnce(MEMBERS);
    const { findByTestId, container } = renderPage();
    await findByTestId("members-table");
    expect(container.querySelector(".score, .rating, [data-count]")).toBeNull();
    expect(container.textContent).not.toMatch(/评分|工分|时长|score|rating|duration/i);
  });
});
