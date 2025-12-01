// src/App.jsx
import React, { useState, useEffect } from "react";
import MapView from "./MapView";
import Hospitals from "./Hospitals";
import API_BASE from "./config";

// ==========================
// GLOBAL NODE COORDINATES
// ==========================
const nodeCoords = {
  A: [12.9716, 77.5946],
  B: [12.9726, 77.6000],
  C: [12.9660, 77.5970],
  D: [12.9600, 77.5900],
  E: [12.9550, 77.5960],
  F: [12.9640, 77.6050],
};


export default function App() {
  const [start, setStart] = useState("A");
  const [end, setEnd] = useState("E");
  const [time, setTime] = useState("");
  const [eta, setEta] = useState(null);
  const [routeData, setRouteData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [mode, setMode] = useState("dijkstra");
  const [error, setError] = useState(null);
  const [hospitalOptions, setHospitalOptions] = useState([]);
  const [accidentLocation, setAccidentLocation] = useState(null);
  const [destinationMode, setDestinationMode] = useState("auto");
  // hospital selection states
  const [highlightHospital, setHighlightHospital] = useState(null);
  const [autoSelectedHospital, setAutoSelectedHospital] = useState(null);
  const [hospitalList, setHospitalList] = useState([]);
  const [selectedHospital, setSelectedHospital] = useState("");

 // ambulance live location
  const [ambulancePos, setAmbulancePos] = useState(null);

  // Prevent infinite loop using a ref guard
  const [hasAutoSelected, setHasAutoSelected] = useState(false);

  function handleHospitalListLoad(sortedList) {

    // 1️⃣ Prevent infinite loop: only update when list actually changes
    const same =
      hospitalOptions.length === sortedList.length &&
      hospitalOptions.every((h, i) =>
        h.id === sortedList[i].id &&
        h.distance === sortedList[i].distance
      );

    if (same) return; // ⛔ stop infinite loop

    // 2️⃣ Update hospitals once
    setHospitalOptions(sortedList);

    // 3️⃣ Auto-select nearest hospital ONCE
    const nearest = sortedList.find(h => h.beds > 0) || sortedList[0];

    if (nearest) {
      const value = `${nearest.lat},${nearest.lon}`;
      if (selectedHospital !== value) {
        setSelectedHospital(value);
        setEnd(value);
        setHighlightHospital(nearest);
      }
    }
  }


  // Sync hospital dropdown → highlight marker on map
  useEffect(() => {
    if (!selectedHospital || hospitalOptions.length === 0) return;

    const found = hospitalOptions.find(
      h => `${h.lat},${h.lon}` === selectedHospital
    );

    if (found) {
      setHighlightHospital(found);
    }
  }, [selectedHospital, hospitalOptions]);



  useEffect(() => {

    if (!time) {
      const now = new Date();
      const offset = now.getTimezoneOffset() * 60000;
      setTime(new Date(now - offset).toISOString().slice(0, 16));
    }
  }, []);

  function nearestNode(lat, lon) {
    let bestNode = "A";
    let bestDist = Infinity;

    Object.entries(nodeCoords).forEach(([key, [nLat, nLon]]) => {
      const d = Math.sqrt((lat - nLat)**2 + (lon - nLon)**2);
      if (d < bestDist) {
        bestDist = d;
        bestNode = key;
      }
    });

    return bestNode;
  }


  async function computeRoute() {
  try {
    setLoading(true);
    setError(null);
    setEta(null);
    setRouteData(null);

    const endpoint = "/route";

  // START parameter
  let startParam;
  if (start.includes(",")) {
    const [lat, lon] = start.split(",").map(Number);
    startParam = nearestNode(lat, lon);
  } else {
    startParam = start; // already A–F
  }

  // END parameter (hospital coords → nearest node)
  let endParam;
  if (selectedHospital) {
    const [hLat, hLon] = selectedHospital.split(",").map(Number);
    endParam = nearestNode(hLat, hLon);
  } else {
    alert("Please select a hospital");
    return;
  }

  // const [hLat, hLon] = selectedHospital.split(",").map(Number);
  // endParam = nearestNode(hLat, hLon);


  // lat,lon of chosen hospital
  
    console.log("REQUEST TO:", API_BASE + endpoint);
    console.log("START SENT:", startParam);
    console.log("END SENT:", endParam);

    console.log("FETCH BODY:", {
      start: startParam,
      end: endParam,
      departure_time: new Date(time).toISOString(),
      alpha: 1.0
    });
    
    // update auto hospital when start changes
    setAutoSelectedHospital(null);

    // --------------------------------
    // 3️⃣ CALL BACKEND API
    // --------------------------------
    const res = await fetch(API_BASE + endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        start: startParam,
        end: endParam,
        departure_time: new Date(time).toISOString(),
        alpha: 1.0,
      }),
    });

    const json = await res.json();
    if (json.error) throw new Error(json.error);

    setEta(json.total_travel_time_min);
    setRouteData(json);
    console.log("ROUTE DATA:", json);

  } catch (err) {
    setError(err.message);
  } finally {
    setLoading(false);
  }
  }


  // Convert start input to lat/lon for distance calculation
  function getStartCoords() {

    // If user selected A–F
    if (nodeCoords[start]) {
      return nodeCoords[start];
    }

    // If user entered coordinate manually
    if (start.includes(",")) {
      return start.split(",").map(Number);
    }

    return [12.9716, 77.5946]; // fallback
  }

  function handleSidebarHospitalClick(h) {
    const coords = `${h.lat},${h.lon}`;

    setSelectedHospital(coords);     // update selected hospital
    setEnd(coords);                  // update route destination
    setHighlightHospital(h);         // highlight on map
  }


  return (
    <div className="min-h-screen bg-stone-500 p-6 font-inter">
      <h1 className="text-4xl font-extrabold text-[var(--accent-red)] mb-6 text-center">
        AmbuRoute 🚑
      </h1>

      <div className="bg-[var(--card-dark)] border border-[var(--border-dark)] 
           shadow-xl p-4 rounded-xl flex flex-wrap gap-4 items-center">


        <select
          className="p-2 border rounded-lg shadow-sm bg-white text-black"
          value={start}
          onChange={(e) => setStart(e.target.value)}
        >
          <option value="A">A (Point A)</option>
          <option value="B">B (Point B)</option>
          <option value="C">C (Point C)</option>
          <option value="D">D (Point D)</option>
          <option value="E">E (Point E)</option>
          <option value="F">F (Point F)</option>
        </select>

        <input
          type="datetime-local"
          className="p-2 border border-slate-300 rounded-lg shadow-sm focus:ring-2 focus:ring-indigo-500 text-black"
          value={time}
          onChange={(e) => setTime(e.target.value)}
        />

        <button
          className="px-6 py-2 bg-[var(--ambulance-red)] hover:bg-red-700 
           text-white rounded-lg shadow-lg transition-all duration-300"


          onClick={computeRoute}

        >
          {loading ? "Calculating..." : "Compute Route"}
        </button>

        <select
          className="p-2 rounded bg-white shadow text-black"
          value={mode}
          onChange={(e) => setMode(e.target.value)}
        >
          <option value="dijkstra">Dijkstra (Optimized)</option>
          <option value="astar">A* (Heuristic)</option>
        </select>

        <div className="px-4 py-2 bg-emerald-100 text-emerald-700 rounded-lg font-semibold shadow">
          {eta ? `ETA: ${eta} min` : "ETA will appear"}
        </div>
      </div>

      

      {error && <div className="text-red-600 mb-2">{error}</div>}

    <div className="flex gap-4 mt-4">

      {/* LEFT SIDE — MAP */}
      <div className="w-3/4 h-[75vh] bg-white shadow rounded overflow-hidden">
        <MapView 
          routeData={routeData}
          highlightHospital={highlightHospital}
          ambulancePos={ambulancePos}
        />
      </div>

      {/* RIGHT SIDE — HOSPITAL SIDEBAR */}
      <div className="w-1/4 h-[75vh] overflow-y-auto">
        <Hospitals
          startCoords={getStartCoords()}
          onSelectHospital={handleSidebarHospitalClick}
          onHospitalListLoad={handleHospitalListLoad}
        />
      </div>

    </div>
    </div>
  );
}
