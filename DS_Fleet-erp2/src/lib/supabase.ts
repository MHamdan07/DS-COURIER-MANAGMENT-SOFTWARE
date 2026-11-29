import { createClient } from '@supabase/supabase-js';
import { config } from './config';

/**
 * Supabase client used EXCLUSIVELY for authentication (sign-in, session management).
 * All business and application data is routed through the Django REST API.
 */
export const supabase = createClient(config.supabaseUrl, config.supabaseAnonKey, {
  auth: {
    autoRefreshToken: true,
    persistSession: true,
    detectSessionInUrl: true,
  },
});
