import { Join } from "@/components/Join";
import constants from "../../../public/saved/constants.json";

/** The size of a field is told in kattha, as on the call; how many make a hectare is known when the site is built. */
export default function JoinPage() {
  return <Join katthaPerHa={constants.katha_per_ha.value} />;
}
