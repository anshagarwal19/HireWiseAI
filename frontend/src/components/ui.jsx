import React, { useEffect, useState } from 'react';
import { CheckCircle2, AlertCircle, X } from 'lucide-react';

const toastListeners = new Set();

export function Button({ variant = 'primary', className = '', ...props }) {
  let variantClass = 'bg-forest text-[#FFFEF9] dark:text-[#101613] hover:bg-forest-hover border border-transparent shadow-[0_1px_2px_rgba(23,60,50,0.14)]';
  if (variant === 'secondary') {
    variantClass = 'bg-surface text-forest border border-hairline hover:bg-stone/75 hover:border-muted/40';
  } else if (variant === 'destructive') {
    variantClass = 'bg-rust-soft text-rust border border-rust-border hover:bg-rust hover:text-white';
  } else if (variant === 'ghost') {
    variantClass = 'bg-transparent text-muted hover:text-forest hover:bg-stone/60 border border-transparent';
  }

  return (
    <button
      {...props}
      className={`inline-flex items-center justify-center gap-2 px-4 py-2 rounded-control font-display text-sm font-medium transition-all duration-150 active:scale-[0.985] disabled:opacity-50 disabled:cursor-not-allowed disabled:active:scale-100 ${variantClass} ${className}`}
    />
  );
}

export function useToast() {
  return {
    toast(message) {
      toastListeners.forEach((listener) => listener(message));
    },
  };
}

export function Toaster() {
  const [message, setMessage] = useState(null);

  useEffect(() => {
    let timeout;
    const showToast = (nextMessage) => {
      setMessage(nextMessage);
      window.clearTimeout(timeout);
      timeout = window.setTimeout(() => setMessage(null), 4000);
    };

    toastListeners.add(showToast);
    return () => {
      toastListeners.delete(showToast);
      window.clearTimeout(timeout);
    };
  }, []);

  if (!message) return null;

  const isDestructive = message.variant === 'destructive';

  return (
    <div
      className={`fixed top-5 right-5 z-50 w-full max-w-sm rounded-card border bg-surface p-4 shadow-popover animate-toast-in flex items-start gap-3 ${
        isDestructive ? 'border-rust-border' : 'border-hairline'
      }`}
      role={isDestructive ? 'alert' : 'status'}
      aria-live="polite"
    >
      <div
        className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full ${
          isDestructive ? 'bg-rust-soft text-rust' : 'bg-sage-soft text-sage-deep'
        }`}
      >
        {isDestructive ? (
          <AlertCircle className="h-4 w-4" strokeWidth={1.75} />
        ) : (
          <CheckCircle2 className="h-4 w-4" strokeWidth={1.75} />
        )}
      </div>
      <div className="min-w-0 flex-1">
        {message.title && (
          <p className="font-display text-sm font-semibold text-ink">{message.title}</p>
        )}
        {message.description && (
          <p className="mt-0.5 text-sm text-muted leading-snug">{message.description}</p>
        )}
      </div>
      <button
        type="button"
        onClick={() => setMessage(null)}
        aria-label="Dismiss notification"
        className="text-muted hover:text-ink p-1 rounded-md hover:bg-stone/70 transition-colors shrink-0"
      >
        <X className="h-3.5 w-3.5" strokeWidth={1.75} />
      </button>
    </div>
  );
}
