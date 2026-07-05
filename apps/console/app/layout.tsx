import type { Metadata } from "next";
import localFont from "next/font/local";
import "./globals.css";
import { Providers } from "./providers";
import { RegisterServiceWorker } from "@/lib/pwa/register-sw";

const geistSans = localFont({
  src: "./fonts/GeistVF.woff",
  variable: "--font-geist-sans",
  weight: "100 900",
});
const geistMono = localFont({
  src: "./fonts/GeistMonoVF.woff",
  variable: "--font-geist-mono",
  weight: "100 900",
});

export const metadata: Metadata = {
  title: "家庭协作沟通平台 控制台",
  description: "Household coordination platform — employer console",
  manifest: "/manifest.json",
};

// Every page needs a live session check (Refine's router bindings read
// useSearchParams internally) — there is no static/cacheable page in an
// authenticated admin console, so opting the whole tree out of static
// prerendering is correct here, not just a build-error workaround.
export const dynamic = "force-dynamic";

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="zh">
      <body className={`${geistSans.variable} ${geistMono.variable}`}>
        <RegisterServiceWorker />
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
