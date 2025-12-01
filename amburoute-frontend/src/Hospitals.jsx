// src/Hospitals.jsx
import React, { useEffect, useState } from "react";
import API_BASE from "./config";

// Haversine distance
function getDistanceKm(lat1, lon1, lat2, lon2) {
  const R = 6371;
  const dLat = ((lat2 - lat1) * Math.PI) / 180;
  const dLon = ((lon2 - lon1) * Math.PI) / 180;

  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(lat1 * Math.PI / 180) *
      Math.cos(lat2 * Math.PI / 180) *
      Math.sin(dLon / 2) ** 2;

  return R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function distanceColor(d) {
  if (d < 2) return "text-green-700 bg-green-100";
  if (d < 5) return "text-yellow-700 bg-yellow-100";
  return "text-red-700 bg-red-100";
}

export default function Hospitals({ startCoords, onSelectHospital, onHospitalListLoad }){
  const [hospitals, setHospitals] = useState([]);

  // FETCH HOSPITALS (only when startCoords changes)
  useEffect(() => {
    async function load() {
      try {
        const res = await fetch(API_BASE + "/hospitals");
        const data = await res.json();
      
        if (startCoords) {
          const [sLat, sLon] = startCoords;
          data.forEach((h) => {
            h.distance = getDistanceKm(sLat, sLon, h.lat, h.lon);
          });
          data.sort((a, b) => a.distance - b.distance);
        }
      
        setHospitals(data);

    // Send list UP ONCE per fetch, not on every re-render
    if (onHospitalListLoad) {
      onHospitalListLoad([...data]);  // send a copy, safe
    }


      } catch (err) {
        console.error("Error fetching hospitals:", err);
      }
    }

    load();
  }, [startCoords]);   // ONLY startCoords


  return (
    <div className="h-full bg-white shadow-lg rounded-xl p-4 overflow-y-auto border border-gray-200">
      <h2 className="text-xl font-semibold mb-4 text-gray-700">
        🏥 Nearest Hospitals
      </h2>

      <div className="space-y-4">
        {hospitals.map((h) => (
          <div
            key={h.id}
            className="p-3 rounded-lg border border-gray-200 shadow-sm hover:shadow-xl bg-[var(--ambulance-white)] transition-all duration-300 hover:-translate-y-1"
          >
            <div className="flex justify-between items-center">
              <h3 className="font-bold text-gray-800 text-lg">{h.name}</h3>
              <span
                className={`px-3 py-1 text-xs rounded-full font-semibold ${
                  h.beds > 0
                    ? "bg-green-100 text-green-700"
                    : "bg-red-100 text-red-700"
                }`}
              >
                {h.beds > 0 ? `${h.beds} Beds` : "No Beds"}
              </span>
            </div>

            <span
              className={`inline-block px-3 py-1 mt-2 rounded-full text-xs font-semibold ${distanceColor(
                h.distance
              )}`}
            >
              {h.distance ? h.distance.toFixed(2) : "—"} km away

            </span>

            {/* This triggers highlight on map */}
            <button
              onClick={() => onSelectHospital(h)}
              className="mt-3 w-full text-black bg-ambulance-red py-1.5 text-sm rounded-md 
                        hover:bg-red-700 transition-all duration-200 hover:scale-[1.02] font-semibold hover:text-white"
            >
              View on Map
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
