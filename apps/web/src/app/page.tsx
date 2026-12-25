import { Home, type Start } from "@/components/Home";
import constants from "../../public/saved/constants.json";
import numbers from "../../public/saved/numbers.json";
import story from "../../public/saved/story.json";

// The figures of the first screens and the story of the day are written into the page when it is built: on a slow line
// nobody reads a sentence with a hole in it. The server's own answer replaces them when it comes.
const START: Start = {
  story: { day: story.day, offer: story.offer, receipt: story.receipt, replay: story.replay } as unknown as Start["story"],
  idle: constants.group_pump_hours_employee.value,
  onContract: constants.group_pump_hours_contract.value,
  beside: numbers.numbers.group_pump.beside,
  dieselPerHour: constants.diesel_water_rs_per_hour.value,
  dieselPerM3: numbers.numbers.price_diesel.value,
  buyers: constants.bihar_farmers_buying_irrigation.value,
};

export default function Page() {
  return <Home start={START} />;
}
