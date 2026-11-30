import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";

import { SITE_URL } from "@/lib/seo";

import "./globals.css";

const rozha = localFont({
  src: "./fonts/RozhaOne-Regular.ttf",
  variable: "--font-rozha",
  display: "swap",
});

const mukta = localFont({
  src: [
    { path: "./fonts/Mukta-Regular.ttf", weight: "400" },
    { path: "./fonts/Mukta-Medium.ttf", weight: "500" },
    { path: "./fonts/Mukta-SemiBold.ttf", weight: "600" },
    { path: "./fonts/Mukta-Bold.ttf", weight: "700" },
  ],
  variable: "--font-mukta",
  display: "swap",
});

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: { default: "Handlooms | Handwoven sarees from India's weaving towns", template: "%s | Handlooms" },
  description:
    "Kanjivaram, Banarasi, Pochampally ikat, Jamdani and more. Every saree is checked before it is listed; enquire by form or WhatsApp.",
};

export const viewport: Viewport = { themeColor: "#2a0b0e" };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en-IN" className={`${rozha.variable} ${mukta.variable}`}>
      <body>{children}</body>
    </html>
  );
}
