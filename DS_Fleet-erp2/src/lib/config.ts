/**
 * Public runtime configuration.
 *
 * Validates required environment variables for Supabase Auth and Django API.
 */

const env = import.meta.env;

const supabaseUrl = env.VITE_SUPABASE_URL as string | undefined;
const supabaseAnonKey = env.VITE_SUPABASE_ANON_KEY as string | undefined;
const apiBase = env.VITE_API_BASE as string | undefined;
const siteUrl = env.VITE_SITE_URL as string | undefined;

const missing: string[] = [];
if (!supabaseUrl) missing.push('VITE_SUPABASE_URL');
if (!supabaseAnonKey) missing.push('VITE_SUPABASE_ANON_KEY');
if (!apiBase) missing.push('VITE_API_BASE');
if (!siteUrl) missing.push('VITE_SITE_URL');

if (missing.length > 0) {
  const msg = `[Momentum Config Error] Missing required environment variable(s): ${missing.join(', ')}. Please check your .env.local file.`;
  console.error(msg);
  throw new Error(msg);
}

export const config = {
  supabaseUrl: supabaseUrl!,
  supabaseAnonKey: supabaseAnonKey!,
  apiBase: apiBase!.replace(/\/$/, ''),
  siteUrl: siteUrl!.replace(/\/$/, ''),
  companyName: 'Momentum Logistics',
} as const;

export type AppConfig = typeof config;
