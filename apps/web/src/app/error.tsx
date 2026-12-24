"use client";

import { useEffect } from "react";
import { Broken } from "@/components/Safety";

export default function PageError({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => console.error(error), [error]);
  return <Broken retry={retry} />;
}
