import { useEffect, useState, useRef, useMemo } from 'react';
import {
  MapContainer,
  TileLayer,
  Marker,
  Polyline,
  useMap,
} from 'react-leaflet';
import L from 'leaflet';
import {
  Play,
  Pause,
  RotateCcw,
  Gauge,
  Power,
  Compass,
} from 'lucide-react';
import { Modal } from '@/components/ui/Modal';
import { Button } from '@/components/ui/Button';
import { EmptyState } from '@/components/ui/EmptyState';
import { formatDateTime } from '@/lib/utils';
import { trackingApi, type TelemetryPoint } from '@/lib/trackingApi';

function ReplayMapController({ center }: { center: [number, number] | null }) {
  const map = useMap();
  useEffect(() => {
    if (center && center[0] && center[1]) {
      map.panTo(center, { animate: true, duration: 0.3 });
    }
  }, [center, map]);
  return null;
}

const startIcon = L.divIcon({
  html: `<div style="background-color: #16a34a; width: 20px; height: 20px; border-radius: 50%; border: 3px solid white; box-shadow: 0 2px 6px rgba(0,0,0,0.4);"></div>`,
  className: 'replay-start-icon',
  iconSize: [20, 20],
  iconAnchor: [10, 10],
});

const endIcon = L.divIcon({
  html: `<div style="background-color: #dc2626; width: 20px; height: 20px; border-radius: 50%; border: 3px solid white; box-shadow: 0 2px 6px rgba(0,0,0,0.4);"></div>`,
  className: 'replay-end-icon',
  iconSize: [20, 20],
  iconAnchor: [10, 10],
});

const currentIcon = L.divIcon({
  html: `
    <div style="position: relative; width: 32px; height: 32px; display: flex; align-items: center; justify-content: center;">
      <div style="position: absolute; width: 32px; height: 32px; border-radius: 50%; background-color: #0284c7; opacity: 0.4; animation: ping 1s cubic-bezier(0,0,0.2,1) infinite;"></div>
      <div style="position: relative; width: 24px; height: 24px; border-radius: 50%; background-color: #0284c7; border: 2.5px solid white; box-shadow: 0 2px 8px rgba(0,0,0,0.4); display: flex; align-items: center; justify-content: center;">
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">
          <polygon points="12 2 19 21 12 17 5 21 12 2"></polygon>
        </svg>
      </div>
    </div>
  `,
  className: 'replay-current-icon',
  iconSize: [32, 32],
  iconAnchor: [16, 16],
});

interface TripReplayModalProps {
  tripId: string;
  tripNo: string;
  isOpen: boolean;
  onClose: () => void;
}

export function TripReplayModal({
  tripId,
  tripNo,
  isOpen,
  onClose,
}: TripReplayModalProps) {
  const [points, setPoints] = useState<TelemetryPoint[]>([]);
  const [loading, setLoading] = useState(false);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [speed, setSpeed] = useState<number>(2); // 1x, 2x, 5x, 10x

  useEffect(() => {
    if (!isOpen || !tripId) return;
    setLoading(true);
    setCurrentIndex(0);
    setIsPlaying(false);

    trackingApi.tripReplay
      .get(tripId)
      .then((data) => {
        setPoints(Array.isArray(data) ? data : []);
      })
      .catch(() => {
        setPoints([]);
      })
      .finally(() => {
        setLoading(false);
      });
  }, [isOpen, tripId]);

  // Animation player loop
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  useEffect(() => {
    if (!isPlaying) {
      if (timerRef.current) clearInterval(timerRef.current);
      return;
    }

    const intervalMs = Math.max(50, Math.floor(600 / speed));
    timerRef.current = setInterval(() => {
      setCurrentIndex((prev) => {
        if (prev >= points.length - 1) {
          setIsPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, intervalMs);

    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, [isPlaying, speed, points.length]);

  const polylinePositions = useMemo(() => {
    return points.map((p) => [Number(p.latitude), Number(p.longitude)] as [number, number]);
  }, [points]);

  const currentPoint = points[currentIndex] || null;

  const summary = useMemo(() => {
    if (points.length === 0) return null;
    let maxSpeed = 0;
    let sumSpeed = 0;

    points.forEach((p) => {
      const sp = Number(p.speed_kmh || 0);
      if (sp > maxSpeed) maxSpeed = sp;
      sumSpeed += sp;
    });

    return {
      count: points.length,
      maxSpeed: maxSpeed.toFixed(0),
      avgSpeed: (sumSpeed / points.length).toFixed(0),
      startTime: points[0].recorded_at,
      endTime: points[points.length - 1].recorded_at,
    };
  }, [points]);

  return (
    <Modal
      open={isOpen}
      onClose={onClose}
      title={`GPS Route Replay — Trip ${tripNo}`}
      size="xl"
    >
      <div className="space-y-4">
        {loading ? (
          <div className="p-12 text-center text-xs text-slate-500">
            Loading telematics data for trip {tripNo}...
          </div>
        ) : points.length === 0 ? (
          <EmptyState
            icon={Compass}
            title="No GPS Telemetry Available"
            description="No telematics breadcrumb points were recorded for this trip. Telemetry points are automatically captured when an IoT tracker is paired with the vehicle during an active trip."
          />
        ) : (
          <>
            {/* Map Canvas */}
            <div className="h-[440px] rounded-xl overflow-hidden border border-slate-200 relative shadow-inner">
              <MapContainer
                center={polylinePositions[0] || [25.2048, 55.2708]}
                zoom={12}
                style={{ width: '100%', height: '100%' }}
              >
                <TileLayer
                  attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                  url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                />

                {currentPoint && (
                  <ReplayMapController
                    center={[Number(currentPoint.latitude), Number(currentPoint.longitude)]}
                  />
                )}

                {/* Whole route track */}
                <Polyline
                  positions={polylinePositions}
                  pathOptions={{ color: '#0284c7', weight: 4, opacity: 0.8 }}
                />

                {/* Traveled portion up to currentIndex */}
                {currentIndex > 0 && (
                  <Polyline
                    positions={polylinePositions.slice(0, currentIndex + 1)}
                    pathOptions={{ color: '#16a34a', weight: 5 }}
                  />
                )}

                {/* Start Marker */}
                {polylinePositions.length > 0 && (
                  <Marker position={polylinePositions[0]} icon={startIcon} />
                )}

                {/* End Marker */}
                {polylinePositions.length > 1 && (
                  <Marker
                    position={polylinePositions[polylinePositions.length - 1]}
                    icon={endIcon}
                  />
                )}

                {/* Current Moving Marker */}
                {currentPoint && (
                  <Marker
                    position={[Number(currentPoint.latitude), Number(currentPoint.longitude)]}
                    icon={currentIcon}
                  />
                )}
              </MapContainer>
            </div>

            {/* Replay Controls & Player */}
            <div className="bg-slate-50 p-3.5 rounded-xl border border-slate-200 space-y-3">
              {/* Timeline Slider */}
              <div className="space-y-1">
                <div className="flex items-center justify-between text-xs text-slate-500 font-mono">
                  <span>Ping {currentIndex + 1} of {points.length}</span>
                  <span>{currentPoint ? formatDateTime(currentPoint.recorded_at) : ''}</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={points.length - 1}
                  value={currentIndex}
                  onChange={(e) => {
                    setCurrentIndex(Number(e.target.value));
                    setIsPlaying(false);
                  }}
                  className="w-full accent-brand-600 cursor-pointer"
                />
              </div>

              {/* Player Control Toolbar */}
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <Button
                    variant="primary"
                    size="sm"
                    icon={isPlaying ? Pause : Play}
                    onClick={() => {
                      if (currentIndex >= points.length - 1) {
                        setCurrentIndex(0);
                      }
                      setIsPlaying(!isPlaying);
                    }}
                  >
                    {isPlaying ? 'Pause' : 'Play'}
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    icon={RotateCcw}
                    onClick={() => {
                      setCurrentIndex(0);
                      setIsPlaying(false);
                    }}
                  >
                    Reset
                  </Button>

                  {/* Speed Selector */}
                  <div className="flex items-center gap-1 bg-white border border-slate-200 rounded-lg p-0.5 ml-2">
                    {[1, 2, 5, 10].map((s) => (
                      <button
                        key={s}
                        onClick={() => setSpeed(s)}
                        className={`px-2 py-0.5 text-xs font-semibold rounded-md transition-colors ${
                          speed === s
                            ? 'bg-brand-900 text-white'
                            : 'text-slate-600 hover:bg-slate-100'
                        }`}
                      >
                        {s}x
                      </button>
                    ))}
                  </div>
                </div>

                {/* Real-time point readout */}
                {currentPoint && (
                  <div className="flex items-center gap-3 text-xs font-mono">
                    <div className="flex items-center gap-1 text-slate-700 bg-white px-2 py-1 rounded-md border border-slate-200">
                      <Gauge className="w-3.5 h-3.5 text-brand-600" />
                      <span className="font-bold">{Number(currentPoint.speed_kmh || 0).toFixed(0)} km/h</span>
                    </div>
                    <div className="flex items-center gap-1 text-slate-700 bg-white px-2 py-1 rounded-md border border-slate-200">
                      <Power className="w-3.5 h-3.5 text-amber-600" />
                      <span>Ignition: {currentPoint.ignition_on ? 'ON' : 'OFF'}</span>
                    </div>
                  </div>
                )}
              </div>
            </div>

            {/* Summary KPI Strip */}
            {summary && (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                <div className="bg-white p-2.5 rounded-lg border border-slate-200">
                  <span className="text-slate-400 block text-[10px] uppercase font-bold">Total Pings</span>
                  <span className="font-bold text-slate-800 font-mono text-sm">{summary.count}</span>
                </div>
                <div className="bg-white p-2.5 rounded-lg border border-slate-200">
                  <span className="text-slate-400 block text-[10px] uppercase font-bold">Max Speed</span>
                  <span className="font-bold text-slate-800 font-mono text-sm">{summary.maxSpeed} km/h</span>
                </div>
                <div className="bg-white p-2.5 rounded-lg border border-slate-200">
                  <span className="text-slate-400 block text-[10px] uppercase font-bold">Avg Speed</span>
                  <span className="font-bold text-slate-800 font-mono text-sm">{summary.avgSpeed} km/h</span>
                </div>
                <div className="bg-white p-2.5 rounded-lg border border-slate-200">
                  <span className="text-slate-400 block text-[10px] uppercase font-bold">Duration</span>
                  <span className="font-medium text-slate-700 text-xs">
                    {formatDateTime(summary.startTime)}
                  </span>
                </div>
              </div>
            )}
          </>
        )}

        <div className="flex justify-end pt-2 border-t border-slate-100">
          <Button variant="outline" size="sm" onClick={onClose}>
            Close
          </Button>
        </div>
      </div>
    </Modal>
  );
}
