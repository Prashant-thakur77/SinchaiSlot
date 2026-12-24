"use client";

import { useCallback, useMemo } from "react";
import { useApi } from "@/lib/api";

// The made-up names of the village as a Hindi reader writes them.
const WORDS: Record<string, string> = Object.fromEntries(
  "Mahesh महेश Ramesh रमेश Gita गीता Suresh सुरेश Kavita कविता Dinesh दिनेश Anita अनीता Rajesh राजेश Sunil सुनील Pooja पूजा Manoj मनोज Rekha रेखा Ajay अजय Sarita सरिता Vinod विनोद Meena मीना Arun अरुण Lalita ललिता Santosh संतोष Usha उषा Pappu पप्पू Kiran किरण Ashok अशोक Sunita सुनीता Ravi रवि Mamta ममता Pramod प्रमोद Sangita संगीता Mukesh मुकेश Babita बबीता Naresh नरेश Shanti शांति Umesh उमेश Rinku रिंकू Kamlesh कमलेश Savitri सावित्री Bablu बबलू Manju मंजू Shankar शंकर Pinki पिंकी Raju राजू Phool फूल Dilip दिलीप Asha आशा Sanjay संजय Nirmala निर्मला Bhola भोला Radha राधा Gopal गोपाल Sushila सुशीला Punam पूनम Nisha निशा Renu रेणु Rani रानी Yadav यादव Sahni सहनी Paswan पासवान Mahto महतो Devi देवी Kumari कुमारी Thakur ठाकुर Ram राम Mandal मंडल"
    .split(" ").reduce<[string, string][]>((all, w, i, list) => (i % 2 ? [...all, [list[i - 1], w]] : all), []),
);
/** A name in Devanagari; a name the table does not know stays as it is. */
export const inHindi = (name: string) => name.split(" ").map((w) => WORDS[w] ?? w).join(" ");

type Farmer = { id: string; name: string; owner?: boolean };
/** The farmers of the village by the number that stands on receipts and in the log. */
export function useNames() {
  const { data } = useApi<{ farmers?: Farmer[] }>("/api/village");
  const names = useMemo(() => new Map((data?.farmers ?? []).map((f) => [f.id, f.name])), [data]);
  const owners = useMemo(() => new Set((data?.farmers ?? []).filter((f) => f.owner).map((f) => f.id)), [data]);
  const named = useCallback((text: string) => text.replace(/\b(?:P\d)?H\d\d\b/g, (id) => names.get(id) ?? id), [names]);
  return { names, named, owners };
}
