import React, { useState, useEffect, useCallback, useRef } from 'react';
import { initializeApp } from 'firebase/app';
import { getAuth, signInAnonymously, signInWithCustomToken, onAuthStateChanged } from 'firebase/auth';
import { getFirestore, doc, setDoc, onSnapshot, collection, query, getDocs } from 'firebase/firestore';

// --- CONFIGURATION CONSTANTS ---
const APP_ID = typeof __app_id !== 'undefined' ? __app_id : 'default-ecotrash-id';
const FIREBASE_CONFIG = typeof __firebase_config !== 'undefined' ? JSON.parse(__firebase_config) : {};
const INITIAL_AUTH_TOKEN = typeof __initial_auth_token !== 'undefined' ? __initial_auth_token : null;

const COLLECTION_NAME = 'trash_bins';
const DEPOT_POS = { x: 5, y: 5 }; // Depot position in percentage (relative map coordinates)
const SIMULATED_TRADITIONAL_DISTANCE = 120.0; // Benchmark for cost comparison

// Initial simulation data (Mirrors Python script data)
const INITIAL_BINS = [
    { id: 'Bin-001', type: 'Residential', recyclable: true, historicalFill: 75, pos: { x: 15, y: 80 }, maintenance: false },
    { id: 'Bin-002', type: 'Restaurant', recyclable: true, historicalFill: 95, pos: { x: 85, y: 15 }, maintenance: false },
    { id: 'Bin-003', type: 'Commercial', recyclable: false, historicalFill: 60, pos: { x: 50, y: 50 }, maintenance: false },
    { id: 'Bin-004', type: 'Residential', recyclable: false, historicalFill: 88, pos: { x: 30, y: 10 }, maintenance: false },
    { id: 'Bin-005', type: 'Restaurant', recyclable: false, historicalFill: 99, pos: { x: 70, y: 35 }, maintenance: false },
    { id: 'Bin-006', type: 'Commercial', recyclable: true, historicalFill: 72, pos: { x: 20, y: 45 }, maintenance: false },
    { id: 'Bin-007', type: 'Residential', recyclable: true, historicalFill: 92, pos: { x: 90, y: 60 }, maintenance: true }, 
    { id: 'Bin-008', type: 'Restaurant', recyclable: false, historicalFill: 85, pos: { x: 40, y: 90 }, maintenance: false },
    { id: 'Bin-009', type: 'Residential', recyclable: false, historicalFill: 55, pos: { x: 10, y: 30 }, maintenance: false },
    { id: 'Bin-010', type: 'Commercial', recyclable: true, historicalFill: 96, pos: { x: 65, y: 75 }, maintenance: false },
    { id: 'Bin-011', type: 'Restaurant', recyclable: true, historicalFill: 70, pos: { x: 25, y: 65 }, maintenance: false },
    { id: 'Bin-012', type: 'Commercial', recyclable: false, historicalFill: 82, pos: { x: 80, y: 45 }, maintenance: false },
];

// --- UTILITY FUNCTIONS (JS translation of Python logic) ---

// ML Prediction Simulation (Determines bin fill level)
const predictFillLevel = (bin) => {
    let prediction = bin.historicalFill;
    
    // Simple linear rules simulation
    if (bin.type === 'Restaurant') {
        prediction += 7;
    } else if (bin.type === 'Commercial') {
        prediction += 2;
    }
    
    // Static adjustment to match Python script's determinism
    if (['Bin-001', 'Bin-005', 'Bin-010'].includes(bin.id)) {
        prediction += 3;
    } else {
        prediction -= 1;
    }
    
    // Ensure bounds
    return Math.min(100, Math.max(50, prediction));
};

// Calculates Euclidean distance between two points
const getDistance = (pos1, pos2) => {
    const dx = pos1.x - pos2.x;
    const dy = pos1.y - pos2.y;
    return Math.sqrt(dx * dx + dy * dy);
};

// Calculates metrics based on the scheduled route
const calculateMetrics = (scheduledBins, totalDistance) => {
    let totalWaste = 0.0;
    let totalRecyclable = 0.0;
    let totalNonRecyclable = 0.0;

    scheduledBins.forEach(bin => {
        const weight = bin.weight;
        totalWaste += weight;
        if (bin.recyclable) {
            totalRecyclable += weight;
        } else {
            totalNonRecyclable += weight;
        }
    });

    const FUEL_RATE = 0.05; // $0.05 per unit distance 
    const optimizedCost = totalDistance * FUEL_RATE;
    const benchmarkCost = SIMULATED_TRADITIONAL_DISTANCE * FUEL_RATE;
    const fuelSaved = benchmarkCost - optimizedCost;
    
    return {
        totalWaste,
        totalRecyclable,
        totalNonRecyclable,
        optimizedCost,
        fuelSaved,
        totalStops: scheduledBins.length,
        totalDistance: totalDistance,
    };
};


// --- MAIN APP COMPONENT ---

const App = () => {
    const [db, setDb] = useState(null);
    const [userId, setUserId] = useState(null);
    const [binsData, setBinsData] = useState([]);
    const [metrics, setMetrics] = useState({
        totalWaste: 0, totalRecyclable: 0, totalNonRecyclable: 0,
        optimizedCost: 0, fuelSaved: 0, totalStops: 0, totalDistance: 0,
    });
    const [routeResult, setRouteResult] = useState({ route: [], routeOrder: [] });

    // Input States
    const [minFillLevel, setMinFillLevel] = useState(80);
    const [truckCapacity, setTruckCapacity] = useState(2000);
    const [recyclableOnly, setRecyclableOnly] = useState(false);
    const [showMaintenance, setShowMaintenance] = useState(true);
    const [isAuthReady, setIsAuthReady] = useState(false);
    
    const truckRef = useRef(null);

    // Utility function to get user-specific Firestore path
    const getCollectionPath = useCallback((uid) => `/artifacts/${APP_ID}/users/${uid}/${COLLECTION_NAME}`, []);

    // --- 1. AI Optimization (Greedy Search Heuristic for TSP) ---
    const optimizeRoute = useCallback((currentBins) => {
        if (!currentBins || currentBins.length === 0) return;

        // 1. Filter Bins: Only include bins that are predicted to be full AND meet filter criteria
        let binsToVisit = currentBins.filter(bin => {
            const meetsFill = bin.predictedFill >= minFillLevel;
            const meetsRecycle = !recyclableOnly || bin.recyclable;
            return meetsFill && meetsRecycle;
        });

        // 2. Greedy Capacity Check
        // Sort by fill level to prioritize 'fuller' bins
        binsToVisit.sort((a, b) => b.predictedFill - a.predictedFill);

        let currentLoad = 0;
        let finalBinsToVisit = [];
        
        for (const bin of binsToVisit) {
            if (currentLoad + bin.weight <= truckCapacity) {
                currentLoad += bin.weight;
                finalBinsToVisit.push(bin);
            }
        }
        
        // 3. TSP Simulation (Greedy Search)
        let currentPos = DEPOT_POS;
        let route = [currentPos];
        let routeOrder = [{ id: 'Depot A', type: 'Depot', isStart: true }];
        let unvisited = [...finalBinsToVisit];
        let totalDistance = 0;

        while (unvisited.length > 0) {
            let closestBin = null;
            let minDistance = Infinity;
            
            for (const bin of unvisited) {
                const dist = getDistance(currentPos, bin.pos);
                if (dist < minDistance) {
                    minDistance = dist;
                    closestBin = bin;
                }
            }

            if (closestBin) {
                route.push(closestBin.pos);
                routeOrder.push({ id: closestBin.id, fill: closestBin.predictedFill, weight: closestBin.weight, type: closestBin.type });
                totalDistance += minDistance;
                currentPos = closestBin.pos;
                unvisited = unvisited.filter(b => b.id !== closestBin.id);
            } else {
                break; 
            }
        }

        // Return to Depot
        const distanceToDepot = getDistance(currentPos, DEPOT_POS);
        route.push(DEPOT_POS);
        routeOrder.push({ id: 'Depot A', type: 'Depot', isEnd: true });
        totalDistance += distanceToDepot;

        setMetrics(calculateMetrics(finalBinsToVisit, totalDistance));
        setRouteResult({ route, routeOrder });
        
        return { route, routeOrder };
    }, [minFillLevel, truckCapacity, recyclableOnly]);


    // --- 2. Firebase Initialization and Data Fetching ---

    // Effect for Firebase Initialization and Auth
    useEffect(() => {
        if (Object.keys(FIREBASE_CONFIG).length === 0) {
            console.error("Firebase config is missing.");
            return;
        }
        
        const app = initializeApp(FIREBASE_CONFIG);
        const firestore = getFirestore(app);
        const authService = getAuth(app);
        setDb(firestore);

        // Authentication Handler
        const handleAuth = async () => {
            return new Promise(resolve => {
                const unsubscribe = onAuthStateChanged(authService, async (user) => {
                    if (user) {
                        setUserId(user.uid);
                    } else {
                        try {
                            if (INITIAL_AUTH_TOKEN) {
                                const cred = await signInWithCustomToken(authService, INITIAL_AUTH_TOKEN);
                                setUserId(cred.user.uid);
                            } else {
                                const anonUser = await signInAnonymously(authService);
                                setUserId(anonUser.user.uid);
                            }
                        } catch (error) {
                            console.error("Auth error:", error);
                        }
                    }
                    setIsAuthReady(true);
                    unsubscribe();
                    resolve();
                });
            });
        };

        handleAuth();
    }, []);

    // Effect for Initial Bin Data Setup
    useEffect(() => {
        const setupInitialBinData = async () => {
            if (!db || !userId) return;

            const collectionRef = collection(db, getCollectionPath(userId));
            try {
                const existingDocs = await getDocs(collectionRef);
                
                if (existingDocs.empty) {
                    for (const bin of INITIAL_BINS) {
                        const predictedFill = predictFillLevel(bin);
                        const docData = { ...bin, predictedFill: predictedFill };
                        await setDoc(doc(collectionRef, bin.id), docData);
                    }
                    console.log("Initial bin data written to Firestore.");
                }
            } catch (error) {
                console.error("Error setting up initial bin data:", error);
            }
        };

        setupInitialBinData();
    }, [db, userId, getCollectionPath]);

    // Effect for Real-time Data Listener
    useEffect(() => {
        if (!db || !userId || !isAuthReady) return;

        const q = query(collection(db, getCollectionPath(userId)));

        const unsubscribe = onSnapshot(q, (snapshot) => {
            const updatedBins = snapshot.docs.map(doc => {
                const data = doc.data();
                return { 
                    ...data, 
                    weight: data.predictedFill * 10 // Calculate weight
                };
            });
            setBinsData(updatedBins);
        }, (error) => {
            console.error("Firestore Listener Error:", error);
        });

        return () => unsubscribe();
    }, [db, userId, isAuthReady, getCollectionPath]);

    // Effect for running optimization whenever data or inputs change
    useEffect(() => {
        optimizeRoute(binsData);
    }, [binsData, minFillLevel, truckCapacity, recyclableOnly, optimizeRoute]);

    // --- 3. Visualization Helpers ---

    const renderRoutePath = () => {
        if (routeResult.route.length <= 1) return null;

        let pathData = "";
        routeResult.route.forEach((pos, index) => {
            // Convert percentage coordinates to SVG absolute path commands
            const x = pos.x;
            const y = pos.y;

            if (index === 0) {
                pathData += `M ${x} ${y} `; // Move to start
            } else {
                pathData += `L ${x} ${y} `; // Line to next point
            }
        });

        return (
            <path
                d={pathData.trim()}
                className="path-segment"
                stroke="#f59e0b"
                strokeWidth="4"
                fill="none"
                strokeDasharray="8 4"
                style={{ animation: 'dash 5s linear infinite' }}
            />
        );
    };

    const animateTruck = useCallback(() => {
        const route = routeResult.route;
        if (route.length <= 1 || !truckRef.current) return;

        let currentStep = 0;
        const truck = truckRef.current;
        
        // Reset truck position to depot
        truck.style.left = `${route[0].x}%`;
        truck.style.top = `${route[0].y}%`;
        truck.style.transition = 'none';

        function moveTruck() {
            if (currentStep >= route.length - 1) {
                currentStep = 0;
                setTimeout(moveTruck, 2000); // Wait at depot
                return;
            }

            const startPos = route[currentStep];
            const endPos = route[currentStep + 1];
            const distance = getDistance(startPos, endPos);
            
            // Duration proportional to distance, capped for smooth animation
            const duration = Math.min(2000, distance * 100); 

            // Set truck position and rotation
            truck.style.transition = `all ${duration / 1000}s linear`;
            truck.style.left = `${endPos.x}%`;
            truck.style.top = `${endPos.y}%`;
            
            const angle = Math.atan2(endPos.y - startPos.y, endPos.x - startPos.x) * (180 / Math.PI);
            truck.style.transform = `translate(-50%, -50%) rotate(${angle}deg)`;

            currentStep++;
            setTimeout(moveTruck, duration);
        }

        // Start animation after a short delay
        setTimeout(moveTruck, 500);

    }, [routeResult.route]);

    useEffect(() => {
        if (routeResult.route.length > 1) {
            animateTruck();
        }
    }, [routeResult.route, animateTruck]);

    // --- 4. Render Components ---

    const MapVisualization = () => {
        const scheduledIds = routeResult.routeOrder
            .filter(r => !r.isStart && !r.isEnd)
            .map(r => r.id);

        return (
            <div id="map-container" className="flex-grow min-h-0 relative rounded-xl shadow-lg bg-[#042f2e] bg-grid-dark overflow-hidden">
                <style jsx="true">{`
                    @keyframes dash {
                        to {
                            stroke-dashoffset: -100;
                        }
                    }
                    .bg-grid-dark {
                        background-image: linear-gradient(0deg, transparent 24%, #14532d 25%, #14532d 26%, transparent 27%, transparent 74%, #14532d 75%, #14532d 76%, transparent 77%), linear-gradient(90deg, transparent 24%, #14532d 25%, #14532d 26%, transparent 27%, transparent 74%, #14532d 75%, #14532d 76%, transparent 77%);
                        background-size: 50px 50px;
                    }
                `}</style>

                {/* SVG Route Line Layer */}
                <svg id="route-line" className="absolute top-0 left-0 w-full h-full pointer-events-none z-10" viewBox="0 0 100 100" preserveAspectRatio="none">
                    {renderRoutePath()}
                </svg>

                {/* Bin Markers */}
                {binsData.map(bin => {
                    const isScheduled = scheduledIds.includes(bin.id);
                    const isMaintenance = bin.maintenance && showMaintenance;
                    
                    const colorClass = isScheduled ? 'bg-emerald-500 border-2 border-emerald-300' : 'bg-slate-500 border border-slate-400';
                    const icon = bin.recyclable ? 'fas fa-recycle' : 'fas fa-trash';
                    
                    return (
                        <React.Fragment key={bin.id}>
                            {/* Maintenance Alert Icon */}
                            {isMaintenance && (
                                <i 
                                    className="fas fa-wrench absolute text-yellow-400 animate-pulse text-sm z-20"
                                    style={{ left: `${bin.pos.x}%`, top: `${bin.pos.y - 3}%`, transform: 'translate(-50%, -100%)' }}
                                    title="Maintenance Required"
                                />
                            )}
                            {/* Bin Marker */}
                            <div 
                                className={`absolute w-5 h-5 rounded-full flex items-center justify-center text-xs text-white shadow-md transition-all bin-marker hover:scale-125 z-10 ${colorClass}`}
                                style={{ left: `${bin.pos.x}%`, top: `${bin.pos.y}%`, transform: 'translate(-50%, -50%)' }}
                            >
                                <i className={icon}></i>
                                {/* Tooltip */}
                                <div className="absolute hidden group-hover:block bg-slate-700 text-xs text-white p-2 rounded-lg -translate-x-1/2 mt-8 whitespace-nowrap z-30 shadow-xl border border-emerald-600">
                                    <span className="font-bold text-emerald-300">{bin.id} ({bin.type})</span><br/>
                                    Predicted Fill: {bin.predictedFill.toFixed(0)}% ({bin.weight.toFixed(0)} kg)<br/>
                                    Recyclable: {bin.recyclable ? 'Yes' : 'No'}<br/>
                                    Status: <span className={isScheduled ? 'text-emerald-300 font-semibold' : 'text-slate-300'}>{isScheduled ? 'SCHEDULED' : 'SKIP'}</span>
                                </div>
                            </div>
                        </React.Fragment>
                    );
                })}

                {/* Depot Marker */}
                <div 
                    className="absolute w-6 h-6 rounded-full flex items-center justify-center text-xs text-white shadow-lg bg-amber-500 border-4 border-amber-800 z-30"
                    style={{ left: `${DEPOT_POS.x}%`, top: `${DEPOT_POS.y}%`, transform: 'translate(-50%, -50%)' }}
                >
                    <i className="fas fa-warehouse text-sm"></i>
                </div>

                {/* Truck Icon (Animated) */}
                <i 
                    ref={truckRef}
                    className="fas fa-truck-moving absolute text-red-500 text-xl z-20" 
                    style={{ left: `${DEPOT_POS.x}%`, top: `${DEPOT_POS.y}%`, transform: 'translate(-50%, -50%)' }}
                />
            </div>
        );
    };

    const RouteReport = () => (
        <div className="bg-slate-800 p-4 rounded-xl shadow-lg border border-slate-700 overflow-y-auto max-h-48">
            <h4 className="text-sm font-semibold text-emerald-400 mb-2 border-b border-slate-700 pb-1">Optimization Route Report</h4>
            <div className="text-xs text-slate-300 space-y-1">
                {routeResult.routeOrder.length > 0 ? (
                    routeResult.routeOrder.map((stop, index) => {
                        let text = stop.id;
                        let color = 'text-slate-300';
                        
                        if (stop.isStart) {
                            text = "Depot A (Start)";
                            color = 'text-amber-400';
                        } else if (stop.isEnd) {
                            text = "Depot A (End)";
                            color = 'text-amber-400';
                        } else {
                            text += ` (${stop.fill.toFixed(0)}%, ${stop.weight.toFixed(0)}kg)`;
                            color = stop.type === 'Residential' ? 'text-blue-300' : stop.type === 'Restaurant' ? 'text-red-300' : 'text-green-300';
                        }

                        return (
                            <div key={index} className="flex items-center">
                                <span className="w-5 h-5 bg-emerald-600 text-white rounded-full flex items-center justify-center text-[10px] font-bold mr-2 flex-shrink-0">{index}</span>
                                <span className={color}>{text}</span>
                            </div>
                        );
                    })
                ) : (
                    <p className="text-slate-500">No bins met the criteria or truck capacity was exceeded. Adjust filters or check data.</p>
                )}
            </div>
        </div>
    );

    const MetricsPanel = () => (
        <div className="grid grid-cols-3 gap-3">
            <MetricCard 
                title="Total Stops" 
                value={metrics.totalStops.toString()} 
                subtext={`Distance: ${metrics.totalDistance.toFixed(2)} units`} 
                color="border-yellow-500"
            />
            <MetricCard 
                title="Total Waste" 
                value={`${metrics.totalWaste.toFixed(0)} kg`} 
                subtext={`R: ${metrics.totalRecyclable.toFixed(0)} kg | Non-R: ${metrics.totalNonRecyclable.toFixed(0)} kg`} 
                color="border-emerald-500"
            />
            <MetricCard 
                title="Fuel Saved" 
                value={`$${metrics.fuelSaved.toFixed(2)}`} 
                subtext={`Cost: $${metrics.optimizedCost.toFixed(2)}`} 
                color={metrics.fuelSaved > 0 ? "border-green-500" : "border-red-500"}
                valueClass={metrics.fuelSaved > 0 ? "text-emerald-400" : "text-red-400"}
            />
        </div>
    );

    return (
        <div className="min-h-screen p-6 bg-slate-900 text-white font-sans">
            <header className="max-w-7xl mx-auto mb-6">
                <h1 className="text-3xl font-bold text-emerald-400 flex items-center">
                    <i className="fas fa-recycle mr-3 text-emerald-500"></i> EcoTrash: Smart Waste Optimizer
                </h1>
                <p className="text-sm text-slate-400 mt-1">
                    User ID: <span className="font-mono text-xs text-slate-300">{userId || 'Loading...'}</span>
                </p>
            </header>

            <main className="max-w-7xl mx-auto grid lg:grid-cols-4 gap-6">
                
                {/* LEFT SIDEBAR: User Input and Controls */}
                <div className="lg:col-span-1 bg-slate-800 p-6 rounded-xl shadow-xl h-fit space-y-6 border border-slate-700">
                    
                    <h2 className="text-xl font-semibold text-white mb-3 border-b border-slate-700 pb-2">Logistics & AI Filters</h2>
                    
                    <InputGroup label="Truck Capacity (kg)" id="truckCapacity" type="number" value={truckCapacity} min="500" onChange={(e) => setTruckCapacity(Number(e.target.value))} />
                    <InputGroup label="Min. Collection Fill (%)" id="minFillLevel" type="number" value={minFillLevel} min="50" max="100" onChange={(e) => setMinFillLevel(Number(e.target.value))} />
                    
                    <ToggleSwitch label="Recycling Priority" checked={recyclableOnly} onChange={() => setRecyclableOnly(!recyclableOnly)} checkedColor="bg-blue-600" />
                    <ToggleSwitch label="Show Maintenance Alerts" checked={showMaintenance} onChange={() => setShowMaintenance(!showMaintenance)} checkedColor="bg-yellow-600" />
                </div>

                {/* MAIN AREA: Map Visualization and Output */}
                <div className="lg:col-span-3 h-[700px] flex flex-col space-y-6">
                    
                    {/* Map Visualization */}
                    <MapVisualization />

                    {/* BOTTOM PANEL: Key Metrics & Report */}
                    <div className="grid grid-cols-2 gap-6">
                        <MetricsPanel />
                        <RouteReport />
                    </div>
                </div>
            </main>

            {/* AI/ML Theory Display */}
            <div className="mt-8 max-w-7xl mx-auto p-4 bg-slate-800 rounded-xl shadow-lg border border-slate-700">
                <h3 className="text-lg font-semibold text-emerald-400 mb-2 flex items-center">
                    <i className="fas fa-robot mr-2"></i> AI & Optimization Theory
                </h3>
                <div className="grid md:grid-cols-2 gap-4 text-sm text-slate-400">
                    <div>
                        <p className="text-slate-300 font-medium">1. ML Prediction (Simulated)</p>
                        <p>A statistical model predicts bin fill-level based on historical data, location type (Restaurant/Residential), and time factors. Only bins predicted to be above the Minimum Fill Level are candidates for collection.</p>
                    </div>
                    <div>
                        <p className="text-slate-300 font-medium">2. AI Optimization (TSP Heuristic)</p>
                        <p>The system uses a **Greedy Search Heuristic** to solve the Traveling Salesperson Problem (TSP), selecting the nearest unscheduled bin until all eligible stops are visited and the truck returns to the depot, minimizing total distance.</p>
                    </div>
                </div>
            </div>
        </div>
    );
};

// --- SUB-COMPONENTS ---

const InputGroup = ({ label, id, type, value, onChange, min, max }) => (
    <div>
        <label htmlFor={id} className="block text-sm font-medium text-slate-300 mb-1">{label}</label>
        <input 
            type={type} 
            id={id} 
            value={value} 
            min={min} 
            max={max}
            onChange={onChange}
            className="w-full p-2 bg-slate-700 border border-slate-600 rounded-lg text-white focus:ring-emerald-500 focus:border-emerald-500 transition duration-150" 
        />
    </div>
);

const ToggleSwitch = ({ label, checked, onChange, checkedColor = 'bg-emerald-600' }) => (
    <div className="flex items-center justify-between">
        <span className="text-sm font-medium text-slate-300">{label}</span>
        <label className="relative inline-flex items-center cursor-pointer">
            <input type="checkbox" checked={checked} onChange={onChange} className="sr-only peer" />
            <div className={`w-11 h-6 bg-slate-700 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all ${checked ? checkedColor : ''}`}></div>
        </label>
    </div>
);

const MetricCard = ({ title, value, subtext, color, valueClass = 'text-white' }) => (
    <div className={`bg-slate-800 p-3 rounded-xl shadow-lg border-l-4 ${color}`}>
        <p className="text-xs text-slate-400">{title}</p>
        <p className={`text-xl font-bold mt-1 ${valueClass}`}>{value}</p>
        <p className="text-xs text-slate-400 mt-1">{subtext}</p>
    </div>
);

export default App;