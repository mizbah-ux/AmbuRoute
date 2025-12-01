// src/MapView.js
import React, { useEffect } from "react";
import { MapContainer, TileLayer, Polyline, Marker, Popup, useMap } from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

// =========================================================
// 1. ADDED: Coordinate Lookup (Must match your App.js)
// =========================================================
const nodeCoords = {
  A: [12.9716, 77.5946],
  B: [12.9726, 77.6000],
  C: [12.9660, 77.5970],
  D: [12.9600, 77.5900],
  E: [12.9550, 77.5960],
  F: [12.9640, 77.6050],
};

// --- Custom Icons ---
function letterIcon(letter, color = "blue") {
  return L.divIcon({
    html: `<div style="
      background:${color};
      color:white;
      width:28px;
      height:28px;
      border-radius:50%;
      display:flex;
      align-items:center;
      justify-content:center;
      font-weight:700;
    ">${letter}</div>`,
    className: ""
  });
}

function selectedHospitalIcon() {
  return L.divIcon({
    html: `<div style="
      background:#22c55e;
      color:white;
      width:34px;
      height:34px;
      border-radius:50%;
      box-shadow:0 0 12px #22c55e;
      display:flex;
      align-items:center;
      justify-content:center;
      font-weight:700;
    ">🏥</div>`,
    className: ""
  });
}

function ambulanceIcon() {
  return L.divIcon({
    html: `<div style="
      background:#000;
      color:white;
      width:30px; height:30px;
      border-radius:50%;
      display:flex;
      align-items:center;
      justify-content:center;
      font-size:14px;
      box-shadow:0 0 8px #000;
    ">🚑</div>`,
    className: ""
  });
}

export default function MapView({ 
  routeData, 
  highlightHospital, 
  ambulancePos 
}) {

  const defaultCenter = [12.9716, 77.5946];

  // =========================================================
  // 2. ADDED: Helper to find the LAST node's coordinates
  // =========================================================
  const getLastNodeCoord = () => {
    // Check if routeData exists and has 'path_nodes' (the backend key)
    if (!routeData || !routeData.path_nodes || routeData.path_nodes.length === 0) return null;
    
    // Get the last node letter (e.g., "D")
    const lastNodeID = routeData.path_nodes[routeData.path_nodes.length - 1];
    
    // Return the coordinate [12.9600, 77.5900]
    return nodeCoords[lastNodeID];
  };

  const lastNodeCoord = getLastNodeCoord();

  return (
    <MapContainer center={defaultCenter} zoom={13} style={{ height: "100%", width: "100%" }}>
    <TileLayer
      url="https://tiles.stadiamaps.com/tiles/alidade_smooth_dark/{z}/{x}/{y}{r}.png"
      attribution='&copy; OpenMapTiles &copy; OpenStreetMap contributors'
    />

      {/* Auto-zoom to hospital */}
      <MapZoomToHospital hospital={highlightHospital} />

      {/* Render Node Markers (A-F) */}
      {Object.entries(nodeCoords).map(([id, coord]) => (
        <Marker
          key={id}
          position={coord}
          icon={letterIcon(id, id === "A" || id === "E" ? "#EF4444" : "#2563EB")}
        >
          <Popup>Node {id}</Popup>
        </Marker>
      ))}

      {/* Render Ambulance */}
      {ambulancePos && ambulancePos.lat && ambulancePos.lon && (
        <Marker
          position={[ambulancePos.lat, ambulancePos.lon]}
          icon={ambulanceIcon()}
        >
          <Popup>Ambulance</Popup>
        </Marker>
      )}

      {/* Render Main Road Route */}
      {routeData?.edges?.map((edge, i) => (
        <Polyline key={i} positions={edge.geometry} weight={6} opacity={0.85} color="#2563EB" />
      ))}

      {/* =========================================================
          3. ADDED: The "Last Mile" Connection Line
         (Connects the last node "D" to the specific Hospital)
         ========================================================= */}
      {highlightHospital && lastNodeCoord && (
        <Polyline
          positions={[
            lastNodeCoord,                                   // From Node (e.g., D)
            [highlightHospital.lat, highlightHospital.lon]   // To Hospital
          ]}
          weight={4}
          dashArray="10, 10"  // Makes it dashed
          color="#16a34a"     // Green color
        />
      )}

      {/* Highlighted Hospital Marker */}
      {highlightHospital && (
        <Marker
          position={[highlightHospital.lat, highlightHospital.lon]}
          icon={selectedHospitalIcon()}
        >
          <Popup>{highlightHospital.name}</Popup>
        </Marker>
      )}

    </MapContainer>
  );
}

// Helper component to handle map animations
function MapZoomToHospital({ hospital }) {
  const map = useMap();

  useEffect(() => {
    if (!hospital) return;
    map.stop(); 
    map.flyTo([hospital.lat, hospital.lon], 16, { duration: 1.5 });
  }, [hospital?.lat, hospital?.lon]);

  return null;
}