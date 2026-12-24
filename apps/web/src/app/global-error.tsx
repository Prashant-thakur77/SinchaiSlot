"use client";

import "./globals.css";
import { Broken } from "@/components/Safety";

export default function GlobalError({ retry }: { error: unknown; retry: () => void }) {
  return (
    <html lang="en">
      <body className="min-h-dvh"><Broken retry={retry} /></body>
    </html>
  );
}
