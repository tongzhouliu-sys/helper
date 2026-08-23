import { render } from "@testing-library/react";
import { NextIntlClientProvider, useTranslations } from "next-intl";
import { describe, expect, it } from "vitest";
import type { AbstractIntlMessages } from "next-intl";

import en from "@/messages/en.json";
import id from "@/messages/id.json";
import tl from "@/messages/tl.json";
import zh from "@/messages/zh.json";

const LOCALES = { zh, en, tl, id } as const;

function flatKeys(obj: Record<string, unknown>, prefix = ""): string[] {
  return Object.entries(obj).flatMap(([k, v]) =>
    typeof v === "object" && v !== null
      ? flatKeys(v as Record<string, unknown>, `${prefix}${k}.`)
      : [`${prefix}${k}`],
  );
}

function flatValues(obj: Record<string, unknown>): string[] {
  return Object.values(obj).flatMap((v) =>
    typeof v === "object" && v !== null ? flatValues(v as Record<string, unknown>) : [String(v)],
  );
}

// G3: no evaluative / scoring / ranking wording in any UI string.
const EVALUATIVE = /score|rating|grade|rank|评分|打分|分数|评级|排名|优秀|差评|penilaian|rating/i;

describe("four-language UI messages", () => {
  it("all four locales share the exact same key set (zero missing keys)", () => {
    const base = flatKeys(zh).sort();
    for (const [name, messages] of Object.entries(LOCALES)) {
      expect(flatKeys(messages).sort(), `${name} keys`).toEqual(base);
    }
  });

  it("no locale carries evaluative wording (G3 review)", () => {
    for (const [name, messages] of Object.entries(LOCALES)) {
      for (const value of flatValues(messages)) {
        expect(EVALUATIVE.test(value), `${name}: ${value}`).toBe(false);
      }
    }
  });

  it("renders a sample across all four languages (snapshot)", () => {
    function Sample() {
      const t = useTranslations("helper");
      return <span>{t("standards")}</span>;
    }
    const rendered = (Object.entries(LOCALES) as [string, AbstractIntlMessages][]).map(
      ([locale, messages]) => {
        const { container } = render(
          <NextIntlClientProvider locale={locale} messages={messages} timeZone="Asia/Singapore">
            <Sample />
          </NextIntlClientProvider>,
        );
        return `${locale}: ${container.textContent}`;
      },
    );
    expect(rendered).toMatchSnapshot();
  });
});
