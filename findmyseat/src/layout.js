import thirdFloorSeats from "./third-floor-seats.json";
import fourthFloorSeats from "./fourth-floor-seats.json";

// To add another floor, copy one block, give it a new id/prefix, its own
// image in /public, and its own seats (place them with the ?edit mode).
export const FLOORS = [
  {
    id: "L3",
    prefix: "L3",               // seat IDs on this floor are L3-1 ... L3-104
    name: "Third Floor",
    image: "/third-floor.png",  // file in findmyseat/public/
    seatSize: 1.3,              // marker width as a % of the plan's width
    seats: thirdFloorSeats,     // { "L3-1": { x, y }, ... } in % of the plan
  },
  {
    id: "L4",
    prefix: "L4",               // seat IDs on this floor are L4-1 ... L4-106
    name: "Fourth Floor",
    image: "/fourth-floor.png",  // file in findmyseat/public/
    seatSize: 1.3,              // marker width as a % of the plan's width
    seats: fourthFloorSeats,     // { "L3-1": { x, y }, ... } in % of the plan
  },
];