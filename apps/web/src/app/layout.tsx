import type { Metadata, Viewport } from "next";
import { Mukta, Yatra_One } from "next/font/google";
import { Safety } from "@/components/Safety";
import "./globals.css";

// Both faces carry Latin and Devanagari, so Hindi and English are set in the same voice.
const yatra = Yatra_One({ variable: "--font-yatra", subsets: ["latin", "devanagari"], weight: "400", display: "swap" });
const mukta = Mukta({ variable: "--font-mukta", subsets: ["latin", "devanagari"], weight: ["400", "500", "600"], display: "swap", preload: false });

export const metadata: Metadata = {
  title: { default: "SinchaiSlot: ride-sharing for solar pumps", template: "%s · SinchaiSlot" },
  description:
    "Ride-sharing for solar pumps: farmers book water by missed call and hear yes only if the sun can finish the field. Water rides first; the empty seats go to a flour mill.",
  manifest: "/manifest.webmanifest",
};

export const viewport: Viewport = { themeColor: "#FBF5E7", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      className={`${yatra.variable} ${mukta.variable}`}
    >
      <body className="min-h-dvh">{children}<Safety /></body>
    </html>
  );
}
