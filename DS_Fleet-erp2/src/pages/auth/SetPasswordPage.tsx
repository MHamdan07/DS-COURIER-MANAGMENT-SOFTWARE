import { useEffect, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { LogoMark } from '@/components/ui/Logo';
import { Button } from '@/components/ui/Button';
import { Field, Input } from '@/components/ui/Field';
import { useToast } from '@/components/ui/Toast';
import { supabase } from '@/lib/supabase';
import { useHead } from '@/lib/useHead';
import { api } from '@/lib/apiClient';
import { useAuth } from '@/lib/auth';

interface UserProfileMeResponse {
  id: string;
  email: string;
  full_name: string;
  must_change_password?: boolean;
}

export function SetPasswordPage() {
  const navigate = useNavigate();
  const toast = useToast();
  const { refresh } = useAuth();
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [checkingSession, setCheckingSession] = useState(true);

  useHead({ title: 'Set Password | Momentum Logistics', noindex: true, path: '/set-password' });

  useEffect(() => {
    let cancelled = false;

    async function checkAccess() {
      try {
        // 1. Must have an active Supabase session in storage
        const { data: { session }, error: sessionErr } = await supabase.auth.getSession();
        if (sessionErr || !session) {
          if (!cancelled) {
            navigate('/login', {
              replace: true,
              state: { error: 'Please sign in with your temporary password.' },
            });
          }
          return;
        }

        // 2. Verify with Supabase Auth that the session is not invalidated or revoked
        const { data: { user: authUser }, error: userErr } = await supabase.auth.getUser();
        if (userErr || !authUser) {
          await supabase.auth.signOut().catch(() => { });
          if (!cancelled) {
            navigate('/login', {
              replace: true,
              state: { error: 'Please sign in with your temporary password.' },
            });
          }
          return;
        }

        // 3. User must have must_change_password = true; otherwise redirect
        const profile = await api.get<UserProfileMeResponse>('/platform/me/').catch(() => null);
        if (!profile || !profile.must_change_password) {
          if (!cancelled) {
            navigate(profile ? '/app' : '/login', {
              replace: true,
              state: profile ? undefined : { error: 'Please sign in with your temporary password.' },
            });
          }
          return;
        }

        if (!cancelled) {
          setCheckingSession(false);
        }
      } catch {
        if (!cancelled) {
          navigate('/login', {
            replace: true,
            state: { error: 'Please sign in with your temporary password.' },
          });
        }
      }
    }

    void checkAccess();

    return () => {
      cancelled = true;
    };
  }, [navigate]);

  async function onSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError(null);

    if (password.length < 8) {
      setError('Password must be at least 8 characters long.');
      return;
    }

    if (password !== confirmPassword) {
      setError('Passwords do not match.');
      return;
    }

    setSubmitting(true);
    try {
      // 1. Update password in Supabase
      const { error: updateErr } = await supabase.auth.updateUser({
        password,
      });

      if (updateErr) {
        const errMsg = updateErr.message || 'Could not set password. Please try again.';
        if (
          errMsg.toLowerCase().includes('auth session missing') ||
          errMsg.toLowerCase().includes('session')
        ) {
          await supabase.auth.signOut().catch(() => { });
          navigate('/login', {
            replace: true,
            state: { error: 'Please sign in with your temporary password.' },
          });
          return;
        }
        setError(errMsg);
        setSubmitting(false);
        return;
      }

      // 2. Call backend complete-password-change (checks hash if same as temp password)
      try {
        await api.post('/platform/me/complete-password-change/', {
          new_password: password,
        });
      } catch (err: any) {
        const message =
          err?.details?.detail ||
          err?.data?.detail ||
          err?.message ||
          'Failed to complete password change.';
        setError(message);
        setSubmitting(false);
        return;
      }

      // 3. Refresh profile so must_change_password becomes false in client state
      try {
        await refresh();
      } catch {
        // Ignore refresh errors
      }

      toast({
        type: 'success',
        title: 'Password set successfully',
        description: 'Your account is now active. Welcome to Momentum!',
      });

      // 4. Redirect to /app
      navigate('/app', { replace: true });
    } catch (err: any) {
      setError(err instanceof Error ? err.message : 'An unexpected error occurred.');
      setSubmitting(false);
    }
  }

  if (checkingSession) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-canvas px-4">
        <div className="flex flex-col items-center gap-3">
          <div className="h-6 w-6 animate-spin rounded-full border-2 border-slate-300 border-t-brand-600" />
          <p className="text-xs text-slate-500">Verifying session...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-canvas px-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex items-center gap-2.5">
          <LogoMark size={32} />
          <span className="font-display text-[16px] font-bold tracking-tight text-brand-950">Momentum Logistics</span>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-card">
          <h1 className="font-display text-lg font-semibold text-brand-950">Set Your Password</h1>
          <p className="mt-1 text-xs text-slate-500">
            Create a secure password to activate your account and access Momentum ERP.
          </p>

          <form onSubmit={onSubmit} className="mt-5 space-y-4">
            {error && (
              <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
                {error}
              </div>
            )}

            <Field label="New Password" required hint="Minimum 8 characters">
              <Input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                required
                autoFocus
              />
            </Field>

            <Field label="Confirm Password" required>
              <Input
                type="password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="••••••••"
                required
              />
            </Field>

            <Button
              type="submit"
              variant="primary"
              className="w-full"
              disabled={submitting}
            >
              {submitting ? 'Setting Password...' : 'Set Password & Access Workspace'}
            </Button>
          </form>
        </div>
      </div>
    </div>
  );
}
