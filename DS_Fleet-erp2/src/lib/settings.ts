import { useEffect, useState } from 'react';
import { api } from './apiClient';

export interface AppSettings {
  currencyCode: string;
  timezone: string;
  dateFormat: string;
  timeFormat: '12h' | '24h';
}

export const DEFAULT_SETTINGS: AppSettings = {
  currencyCode: 'PKR',
  timezone: 'Asia/Karachi',
  dateFormat: 'DD/MM/YYYY',
  timeFormat: '12h',
};

let currentSettings: AppSettings = { ...DEFAULT_SETTINGS };
const listeners: Array<(settings: AppSettings) => void> = [];

export function getAppSettings(): AppSettings {
  return currentSettings;
}

export function setAppSettings(newSettings: Partial<AppSettings>): void {
  currentSettings = { ...currentSettings, ...newSettings };
  listeners.forEach((l) => l(currentSettings));
}

export function subscribeSettings(listener: (settings: AppSettings) => void): () => void {
  listeners.push(listener);
  return () => {
    const idx = listeners.indexOf(listener);
    if (idx >= 0) listeners.splice(idx, 1);
  };
}

export function useSettings(): AppSettings & { currency: string } {
  const [settings, setSettings] = useState<AppSettings>(currentSettings);
  useEffect(() => {
    return subscribeSettings((s) => setSettings({ ...s }));
  }, []);
  return { ...settings, currency: settings.currencyCode };
}

export interface BackendSettingsPayload {
  currency_code?: string;
  timezone?: string;
  date_format?: string;
  time_format?: string;
}

/**
 * Loads global settings from the backend once after login.
 * - Reads settings from /platform/me/ profile first.
 * - Falls back to GET /platform/settings/ only if permitted and not provided by /me.
 * - Gracefully falls back to UAE defaults (AED, Asia/Dubai, DD/MM/YYYY) if 403 Forbidden.
 */
export async function loadGlobalSettings(
  userPermissions: string[] = [],
  profileSettings?: BackendSettingsPayload | null,
): Promise<AppSettings> {
  // If settings were provided directly by /platform/me/, apply them first
  if (profileSettings && (profileSettings.currency_code || profileSettings.timezone || profileSettings.date_format || profileSettings.time_format)) {
    const tf = profileSettings.time_format === '24h' ? '24h' : '12h';
    setAppSettings({
      currencyCode: profileSettings.currency_code || DEFAULT_SETTINGS.currencyCode,
      timezone: profileSettings.timezone || DEFAULT_SETTINGS.timezone,
      dateFormat: profileSettings.date_format || DEFAULT_SETTINGS.dateFormat,
      timeFormat: tf,
    });
    return currentSettings;
  }

  // If user lacks platform:read, skip direct endpoint call to avoid 403
  if (!userPermissions.includes('platform:read') && !userPermissions.includes('super_admin')) {
    setAppSettings(DEFAULT_SETTINGS);
    return currentSettings;
  }

  try {
    const res = await api.get<{
      results?: Array<{ setting_key: string; setting_value: unknown }>;
    } | Array<{ setting_key: string; setting_value: unknown }>>('/platform/settings/');

    const items = Array.isArray(res) ? res : res?.results ?? [];
    const settingsMap = new Map<string, string>();
    for (const item of items) {
      if (item.setting_key && item.setting_value !== undefined && item.setting_value !== null) {
        settingsMap.set(item.setting_key, String(item.setting_value));
      }
    }

    const tf = settingsMap.get('time_format') === '24h' ? '24h' : '12h';
    setAppSettings({
      currencyCode: settingsMap.get('currency_code') || DEFAULT_SETTINGS.currencyCode,
      timezone: settingsMap.get('timezone') || DEFAULT_SETTINGS.timezone,
      dateFormat: settingsMap.get('date_format') || DEFAULT_SETTINGS.dateFormat,
      timeFormat: tf,
    });
  } catch {
    // If endpoint fails or returns 403, safely use defaults
    setAppSettings(DEFAULT_SETTINGS);
  }

  return currentSettings;
}
