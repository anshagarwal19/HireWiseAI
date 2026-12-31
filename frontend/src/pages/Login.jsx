import React, { useState } from 'react';
import { AlertCircle, Loader2, LockKeyhole } from 'lucide-react';
import { useAuth } from '../auth/AuthContext';

export default function Login() {
  const { signIn, signUp, isConfigured } = useAuth();
  const [mode, setMode] = useState('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError('');
    setNotice('');
    setIsSubmitting(true);
    try {
      if (mode === 'login') {
        await signIn(email.trim(), password);
      } else {
        const result = await signUp(email.trim(), password);
        if (!result.session) {
          setNotice('Check your email to confirm your account, then sign in.');
        }
      }
    } catch (submitError) {
      setError(submitError.message || 'Authentication failed. Try again.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <main className="min-h-screen bg-canvas text-ink flex items-center justify-center px-5 py-10">
      <section className="w-full max-w-md card-editorial p-7 sm:p-9">
        <div className="mx-auto mb-5 w-12 h-12 rounded-xl bg-forest text-white flex items-center justify-center">
          <LockKeyhole className="w-5 h-5" />
        </div>
        <p className="text-center text-[11px] font-medium uppercase tracking-[0.1em] text-muted">
          HireWise AI · Secure HR workspace
        </p>
        <h1 className="mt-2 text-center font-display text-2xl font-semibold">
          {mode === 'login' ? 'Sign in to your account' : 'Create your HR account'}
        </h1>
        <p className="mt-2 text-center text-sm text-muted">
          Each account has a private workspace for its hiring data.
        </p>

        {!isConfigured && (
          <div className="mt-6 rounded-control border border-rust-border bg-rust-soft p-3 text-sm text-rust">
            Set <code>VITE_SUPABASE_URL</code> and <code>VITE_SUPABASE_ANON_KEY</code> in
            the frontend deployment environment, then rebuild the app.
          </div>
        )}

        {error && (
          <div role="alert" className="mt-6 flex gap-2 rounded-control border border-rust-border bg-rust-soft p-3 text-sm text-rust">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}
        {notice && (
          <div role="status" className="mt-6 rounded-control border border-sage-border bg-sage-soft p-3 text-sm text-sage-deep">
            {notice}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <label className="block">
            <span className="label-editorial">Work email</span>
            <input
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              className="input-editorial"
              placeholder="you@company.com"
            />
          </label>
          <label className="block">
            <span className="label-editorial">Password</span>
            <input
              type="password"
              autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              minLength={8}
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              className="input-editorial"
              placeholder="At least 8 characters"
            />
          </label>
          <button
            type="submit"
            disabled={!isConfigured || isSubmitting}
            className="btn-primary w-full justify-center"
          >
            {isSubmitting && <Loader2 className="h-4 w-4 animate-spin" />}
            {isSubmitting ? 'Please wait…' : mode === 'login' ? 'Sign in' : 'Create account'}
          </button>
        </form>

        <p className="mt-5 text-center text-sm text-muted">
          {mode === 'login' ? 'New to HireWise?' : 'Already have an account?'}{' '}
          <button
            type="button"
            onClick={() => {
              setMode(mode === 'login' ? 'signup' : 'login');
              setError('');
              setNotice('');
            }}
            className="font-medium text-forest underline underline-offset-2"
          >
            {mode === 'login' ? 'Create account' : 'Sign in'}
          </button>
        </p>
      </section>
    </main>
  );
}
