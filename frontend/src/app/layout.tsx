import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import "@fontsource-variable/bricolage-grotesque";
import "@fontsource-variable/instrument-sans";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Stokvia", template: "%s · Stokvia" },
  description: "Inventory, production and sales management by Istack Integrated Solutions Ltd.",
  robots: { index: false, follow: false },
};

export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#2445e8" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
