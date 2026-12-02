import { useEffect, useState } from "react";
import { FLOORS } from "./layout";

const API_URL = `http://${window.location.hostname}:8000/seats`;
const POLL_MS = 3000;
const STALE_SECONDS = 15;
const EDIT_MODE = new URLSearchParams(window.location.search).has("edit");
const DRAFT_KEY = "findmyseat-layout-draft";
const ZOOMS = [1, 1.5, 2, 3];

// Colours are drawn right on top of the plan's own seat icons.
const STYLES = {
  free: "bg-emerald-500",
  pending: "bg-yellow-400 animate-pulse",
  occupied: "bg-red-500",
};
const UNKNOWN = "bg-slate-400"; // no camera data for this seat

function loadDraft() {
  try {
    return JSON.parse(localStorage.getItem(DRAFT_KEY)) || {};
  } catch {
    return {};
  }
}

function seatNumber(id) {
  return Number(id.split("-")[1]);
}

function Seat({ id, pos, size, status, offline, edit, onClick }) {
  return (
    <div
      onClick={onClick}
      title={`${id}: ${status ?? "no data"}`}
      className={`absolute -translate-x-1/2 -translate-y-1/2 rounded-[3px] ring-1 ring-black/25 transition-colors duration-500 ${
        STYLES[status] ?? UNKNOWN
      } ${offline ? "opacity-50" : ""} ${edit ? "cursor-pointer hover:ring-2 hover:ring-blue-500" : ""}`}
      style={{ left: `${pos.x}%`, top: `${pos.y}%`, width: `${size}%`, aspectRatio: "1", minWidth: 7 }}
    />
  );
}

export default function App() {
  const [statuses, setStatuses] = useState({});
  const [offline, setOffline] = useState(false);
  const [lastOk, setLastOk] = useState(null);
  const [floorId, setFloorId] = useState(FLOORS[0].id);
  const [zoom, setZoom] = useState(1);
  const [draft, setDraft] = useState(loadDraft);

  useEffect(() => {
    const load = async () => {
      try {
        const res = await fetch(API_URL);
        const json = await res.json();
        setStatuses(json.seats || {});
        const stale = (json.age ?? 9999) > STALE_SECONDS;
        setOffline(stale);
        if (!stale) setLastOk(new Date());
      } catch {
        setOffline(true);
      }
    };
    load();
    const id = setInterval(load, POLL_MS);
    return () => clearInterval(id);
  }, []);

  // In edit mode a draft saved in this browser overrides layout.js
  const seatsOf = (f) => (EDIT_MODE ? draft[f.id] ?? f.seats : f.seats);
  const floor = FLOORS.find((f) => f.id === floorId);
  const seats = seatsOf(floor);
  const ids = Object.keys(seats);

  const writeDraft = (d) => {
    setDraft(d);
    try {
      localStorage.setItem(DRAFT_KEY, JSON.stringify(d));
    } catch {}
  };
  const saveSeats = (next) => writeDraft({ ...draft, [floor.id]: next });
  const resetDraft = () => {
    const d = { ...draft };
    delete d[floor.id];
    writeDraft(d);
  };

  const nums = ids.map(seatNumber).filter(Number.isFinite);
  const nextN = (nums.length ? Math.max(...nums) : 0) + 1;

  const placeSeat = (e) => {
    if (!EDIT_MODE) return;
    const r = e.currentTarget.getBoundingClientRect();
    const x = +(((e.clientX - r.left) / r.width) * 100).toFixed(2);
    const y = +(((e.clientY - r.top) / r.height) * 100).toFixed(2);
    saveSeats({ ...seats, [`${floor.prefix}-${nextN}`]: { x, y } });
  };
  const removeSeat = (id) => {
    const next = { ...seats };
    delete next[id];
    saveSeats(next);
  };

  const countFree = (f) => Object.keys(seatsOf(f)).filter((id) => statuses[id] === "free").length;
  const free = ids.filter((id) => statuses[id] === "free").length;
  const occupied = ids.filter((id) => statuses[id] === "occupied").length;
  const covered = ids.filter((id) => statuses[id] && statuses[id] !== "unknown").length;

  return (
    <div className="min-h-screen bg-gray-900 text-white p-4 sm:p-6">
      <h1 className="text-3xl font-bold text-center">FindMySeat</h1>
      <p className="text-center text-gray-400 mb-6">RVCE Library · live seat availability</p>

      {offline && (
        <div className="max-w-xl mx-auto mb-6 rounded-lg bg-red-900/60 border border-red-500 p-3 text-center">
          Live data unavailable. Seat colours may be out of date.
        </div>
      )}

      {FLOORS.length > 1 && (
        <div className="flex justify-center gap-3 mb-4">
          {FLOORS.map((f) => (
            <button
              key={f.id}
              onClick={() => setFloorId(f.id)}
              className={`px-4 py-2 rounded-lg border text-sm font-semibold ${
                f.id === floorId
                  ? "bg-white text-gray-900 border-white"
                  : "bg-gray-800 text-gray-300 border-gray-600 hover:bg-gray-700"
              }`}
            >
              {f.name}
              {!offline && <span className="ml-2 text-green-500">{countFree(f)} free</span>}
            </button>
          ))}
        </div>
      )}

      <p className="text-center mb-3">
        <span className="font-semibold">{floor.name}</span>
        {!offline && covered > 0 && (
          <>
            {" · "}
            <span className="text-green-400 font-bold">{free}</span> free ·{" "}
            <span className="text-red-400 font-bold">{occupied}</span> occupied
          </>
        )}
      </p>

      <div className="flex justify-center items-center gap-2 mb-3 text-sm">
        <span className="text-gray-400">Zoom</span>
        {ZOOMS.map((z) => (
          <button
            key={z}
            onClick={() => setZoom(z)}
            className={`px-3 py-1 rounded border ${
              z === zoom ? "bg-white text-gray-900 border-white" : "bg-gray-800 border-gray-600 hover:bg-gray-700"
            }`}
          >
            {z}×
          </button>
        ))}
      </div>

      {/* Plan with a marker over every seat icon. The plan scrolls sideways when zoomed. */}
      <div className="max-w-6xl mx-auto overflow-x-auto rounded-xl border border-gray-700 bg-white">
        <div
          className="relative select-none"
          onClick={placeSeat}
          style={{ width: `${zoom * 100}%`, cursor: EDIT_MODE ? "crosshair" : "default" }}
        >
          {floor.image ? (
            <img src={floor.image} alt={`${floor.name} layout`} draggable={false} className="w-full h-auto block" />
          ) : (
            <div className="w-full aspect-video bg-gray-800 grid place-items-center text-gray-500">
              Layout not added yet
            </div>
          )}
          {ids.map((id) => (
            <Seat
              key={id}
              id={id}
              pos={seats[id]}
              size={floor.seatSize ?? 1.3}
              status={statuses[id]}
              offline={offline}
              edit={EDIT_MODE}
              onClick={(e) => {
                e.stopPropagation();
                if (EDIT_MODE) removeSeat(id);
              }}
            />
          ))}
        </div>
      </div>

      <div className="flex gap-5 justify-center flex-wrap text-sm text-gray-300 mt-6">
        <span className="flex items-center gap-2"><i className="w-3 h-3 rounded-sm bg-emerald-500" /> Free</span>
        <span className="flex items-center gap-2"><i className="w-3 h-3 rounded-sm bg-yellow-400" /> Someone just arrived</span>
        <span className="flex items-center gap-2"><i className="w-3 h-3 rounded-sm bg-red-500" /> Occupied</span>
        <span className="flex items-center gap-2"><i className="w-3 h-3 rounded-sm bg-slate-400" /> No camera coverage / offline</span>
      </div>

      {lastOk && (
        <p className="text-center text-xs text-gray-500 mt-4">Last updated {lastOk.toLocaleTimeString()}</p>
      )}

      {EDIT_MODE && (
        <div className="max-w-6xl mx-auto mt-6 rounded-lg border border-blue-500 bg-blue-900/30 p-4 text-sm">
          <p className="font-semibold mb-1">Edit mode · {floor.name}</p>
          <p className="text-gray-300 mb-3">
            Click empty space on the plan to add the next seat ({floor.prefix}-{nextN}). Click a marker to delete it.
            Hover a marker to see its ID. Use the zoom buttons for precise clicks.
          </p>
          <div className="flex gap-2 mb-3">
            <button
              onClick={() => nums.length && removeSeat(`${floor.prefix}-${Math.max(...nums)}`)}
              className="px-3 py-1 rounded bg-gray-700 hover:bg-gray-600"
            >
              Remove last seat
            </button>
            <button onClick={resetDraft} className="px-3 py-1 rounded bg-gray-700 hover:bg-gray-600">
              Reset to saved layout
            </button>
          </div>
          <textarea
            readOnly
            value={JSON.stringify(seats, null, 2)}
            onFocus={(e) => e.target.select()}
            className="w-full h-40 bg-gray-900 border border-gray-600 rounded p-2 font-mono text-xs"
          />
          <p className="text-gray-400 mt-2">
            If you changed anything, replace the contents of <code>src/third-floor-seats.json</code> with this text.
          </p>
        </div>
      )}
    </div>
  );
}
