import type { Trip, Dispatch } from './opsApi';
import type { Vehicle, Driver, DriverLookupItem } from './masterdataApi';

export const OPEN_TRIP_STATUSES = [
  'created',
  'dispatched',
  'started',
  'in_transit',
  'arrived',
  'delivered',
] as const;

export const BUSY_DISPATCH_STATUSES = [
  'planned',
  'authorized',
] as const;

export interface BusyResourceIds {
  busyVehicleIds: Set<string>;
  busyTrailerIds: Set<string>;
  busyDriverIds: Set<string>;
}

function extractResourceId(val: unknown): string | null {
  if (!val) return null;
  if (typeof val === 'string') return val;
  if (typeof val === 'object' && val !== null) {
    if ('id' in val && typeof (val as { id: unknown }).id === 'string') {
      return (val as { id: string }).id;
    }
    if ('pk' in val && typeof (val as { pk: unknown }).pk === 'string') {
      return (val as { pk: string }).pk;
    }
  }
  return String(val);
}

/**
 * Checks whether a trip is in an open/in-progress state.
 * Open statuses: created, dispatched, started, in_transit, arrived, delivered.
 * Completed/verified/closed/cancelled trips are NOT open.
 */
export function isOpenTrip(trip: Trip): boolean {
  if (!trip.status) return false;
  return (OPEN_TRIP_STATUSES as readonly string[]).includes(trip.status.toLowerCase());
}

/**
 * Checks whether a dispatch is in a status that blocks resources.
 * Only 'planned' or 'authorized' block resources.
 * Confirmed dispatches never block on their own — the trip status decides.
 * Cancelled dispatches never block.
 */
export function isBusyDispatch(dispatch: Dispatch): boolean {
  if (dispatch.is_active === false) return false;
  if (!dispatch.status) return false;
  return (BUSY_DISPATCH_STATUSES as readonly string[]).includes(dispatch.status.toLowerCase());
}

/**
 * Calculates busy resource IDs for vehicles, trailers, and drivers based on:
 * 1. Open trips (status in created, dispatched, started, in_transit, arrived, delivered).
 * 2. Active dispatches with status planned or authorized (not confirmed, not cancelled).
 */
export function getBusyResourceIds(
  trips: Trip[],
  dispatches: Dispatch[],
): BusyResourceIds {
  const busyVehicleIds = new Set<string>();
  const busyTrailerIds = new Set<string>();
  const busyDriverIds = new Set<string>();

  // 1. OPEN trips block their assigned vehicle, trailer, and driver
  for (const t of trips) {
    if (isOpenTrip(t)) {
      const vId = extractResourceId(t.vehicle);
      const trId = extractResourceId(t.trailer);
      const drId = extractResourceId(t.driver);
      if (vId) busyVehicleIds.add(vId);
      if (trId) busyTrailerIds.add(trId);
      if (drId) busyDriverIds.add(drId);
    }
  }

  // 2. Dispatches with status 'planned' or 'authorized' block their resources
  // Confirmed dispatches do not block on their own; their trip status decides.
  for (const d of dispatches) {
    if (isBusyDispatch(d)) {
      const vId = extractResourceId(d.vehicle);
      const trId = extractResourceId(d.trailer);
      const drId = extractResourceId(d.driver);
      if (vId) busyVehicleIds.add(vId);
      if (trId) busyTrailerIds.add(trId);
      if (drId) busyDriverIds.add(drId);
    }
  }

  return { busyVehicleIds, busyTrailerIds, busyDriverIds };
}

/**
 * Checks if a vehicle is available for dispatch:
 * - vehicle_type_category must be 'prime_mover'
 * - current_status must be 'available'
 * - must not be soft-deleted
 * - not busy on an open trip or a planned/authorized dispatch
 */
export function isPrimeMoverAvailable(
  vehicle: Vehicle,
  busyVehicleIds: Set<string>,
): boolean {
  const category = (
    vehicle.vehicle_type_category ||
    (vehicle as unknown as Record<string, unknown>).category ||
    ((vehicle as unknown as Record<string, unknown>).vehicle_type as Record<string, unknown> | undefined)?.category ||
    ''
  );
  if (String(category).toLowerCase() !== 'prime_mover') return false;
  if ((vehicle as unknown as Record<string, unknown>).is_deleted || (vehicle as unknown as Record<string, unknown>).deleted_at) {
    return false;
  }
  const status = (vehicle.current_status || '').toLowerCase();
  if (status !== 'available') return false;
  return !busyVehicleIds.has(vehicle.id);
}

/**
 * Checks if a trailer is available for dispatch:
 * - vehicle_type_category in ['trailer', 'container']
 * - current_status must be 'available'
 * - must not be soft-deleted
 * - not busy on an open trip or a planned/authorized dispatch
 */
export function isTrailerAvailable(
  vehicle: Vehicle,
  busyTrailerIds: Set<string>,
): boolean {
  const category = (
    vehicle.vehicle_type_category ||
    (vehicle as unknown as Record<string, unknown>).category ||
    ((vehicle as unknown as Record<string, unknown>).vehicle_type as Record<string, unknown> | undefined)?.category ||
    ''
  );
  if (!['trailer', 'container'].includes(String(category).toLowerCase())) return false;
  if ((vehicle as unknown as Record<string, unknown>).is_deleted || (vehicle as unknown as Record<string, unknown>).deleted_at) {
    return false;
  }
  const status = (vehicle.current_status || '').toLowerCase();
  if (status !== 'available') return false;
  return !busyTrailerIds.has(vehicle.id);
}

/**
 * Checks if a driver is available for dispatch:
 * - status must be 'active'
 * - must not be soft-deleted
 * - not busy on an open trip or a planned/authorized dispatch
 */
export function isDriverAvailable(
  driver: Driver | DriverLookupItem,
  busyDriverIds: Set<string>,
): boolean {
  const drv = driver as unknown as Record<string, unknown>;
  if (drv.is_deleted || drv.deleted_at) return false;
  if (drv.is_active === false) return false;
  const status = (driver.status || '').toLowerCase();
  const isActive = status === 'active' || (!driver.status && drv.is_active !== false);
  if (!isActive) return false;
  return !busyDriverIds.has(driver.id);
}

/**
 * Unified helper returning available resources and busy sets for dispatch planning.
 */
export function getAvailableDispatchResources(params: {
  vehicles: Vehicle[];
  drivers: Array<Driver | DriverLookupItem>;
  trips: Trip[];
  dispatches: Dispatch[];
}) {
  const { vehicles, drivers, trips, dispatches } = params;
  const { busyVehicleIds, busyTrailerIds, busyDriverIds } = getBusyResourceIds(
    trips,
    dispatches,
  );

  const availablePrimeMovers = vehicles.filter((v) =>
    isPrimeMoverAvailable(v, busyVehicleIds),
  );

  const availableTrailers = vehicles.filter((v) =>
    isTrailerAvailable(v, busyTrailerIds),
  );

  const availableDrivers = drivers.filter((d) =>
    isDriverAvailable(d, busyDriverIds),
  );

  return {
    availablePrimeMovers,
    availableTrailers,
    availableDrivers,
    busyVehicleIds,
    busyTrailerIds,
    busyDriverIds,
  };
}
