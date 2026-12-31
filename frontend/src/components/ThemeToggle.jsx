import React, { useEffect, useRef, useState } from 'react';
import { flushSync } from 'react-dom';

export default function ThemeToggle() {
  const [isDark, setIsDark] = useState(() =>
    typeof document !== 'undefined'
      ? document.documentElement.classList.contains('dark')
      : false
  );
  const [pulseKey, setPulseKey] = useState(0);
  const buttonRef = useRef(null);

  useEffect(() => {
    const sync = () => {
      setIsDark(document.documentElement.classList.contains('dark'));
    };
    window.addEventListener('storage', sync);
    return () => window.removeEventListener('storage', sync);
  }, []);

  const applyTheme = (nextDark) => {
    document.documentElement.classList.toggle('dark', nextDark);
    try {
      localStorage.setItem('hirewise-theme', nextDark ? 'dark' : 'light');
    } catch {
      // Ignore storage restrictions
    }
    setIsDark(nextDark);
  };

  const handleToggle = (event) => {
    const nextDark = !isDark;
    setPulseKey((k) => k + 1);

    const prefersReducedMotion =
      typeof window !== 'undefined' &&
      window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    if (!document.startViewTransition || prefersReducedMotion) {
      applyTheme(nextDark);
      return;
    }

    const rect = buttonRef.current?.getBoundingClientRect();
    const x = rect ? rect.left + rect.width / 2 : event.clientX;
    const y = rect ? rect.top + rect.height / 2 : event.clientY;
    const endRadius = Math.hypot(
      Math.max(x, window.innerWidth - x),
      Math.max(y, window.innerHeight - y)
    );

    const transition = document.startViewTransition(() => {
      flushSync(() => {
        applyTheme(nextDark);
      });
    });

    transition.ready.then(() => {
      document.documentElement.animate(
        {
          clipPath: [
            `circle(0px at ${x}px ${y}px)`,
            `circle(${endRadius}px at ${x}px ${y}px)`,
          ],
        },
        {
          duration: 560,
          easing: 'cubic-bezier(0.22, 1, 0.36, 1)',
          pseudoElement: '::view-transition-new(root)',
        }
      );
    });
  };

  return (
    <button
      ref={buttonRef}
      type="button"
      onClick={handleToggle}
      aria-label={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
      title={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
      className="group relative inline-flex h-9 w-9 items-center justify-center rounded-full border border-hairline bg-surface text-ink shadow-card transition-all duration-200 hover:border-sage hover:shadow-card-hover active:scale-95 overflow-visible"
    >
      {/* Radial ripple burst on click */}
      {pulseKey > 0 && (
        <span
          key={pulseKey}
          aria-hidden="true"
          className={`pointer-events-none absolute inset-0 rounded-full border animate-ripple-out ${
            isDark ? 'border-bronze' : 'border-sage'
          }`}
        />
      )}

      {/* Animated Sun <-> Moon morph SVG */}
      <span className="relative h-[18px] w-[18px] flex items-center justify-center">
        {/* Sun icon (visible in light mode) */}
        <svg
          viewBox="0 0 24 24"
          fill="none"
          aria-hidden="true"
          className={`absolute inset-0 h-[18px] w-[18px] text-bronze-deep transition-all duration-500 ease-[cubic-bezier(0.22,1,0.36,1)] ${
            isDark
              ? 'scale-0 rotate-90 opacity-0'
              : 'scale-100 rotate-0 opacity-100 group-hover:rotate-12'
          }`}
        >
          <circle cx="12" cy="12" r="4.2" fill="currentColor" fillOpacity="0.18" stroke="currentColor" strokeWidth="1.75" />
          <g stroke="currentColor" strokeWidth="1.75" strokeLinecap="round">
            <line x1="12" y1="2.5" x2="12" y2="4.6" />
            <line x1="12" y1="19.4" x2="12" y2="21.5" />
            <line x1="2.5" y1="12" x2="4.6" y2="12" />
            <line x1="19.4" y1="12" x2="21.5" y2="12" />
            <line x1="5.3" y1="5.3" x2="6.8" y2="6.8" />
            <line x1="17.2" y1="17.2" x2="18.7" y2="18.7" />
            <line x1="18.7" y1="5.3" x2="17.2" y2="6.8" />
            <line x1="6.8" y1="17.2" x2="5.3" y2="18.7" />
          </g>
        </svg>

        {/* Crescent Moon + Twinkling Star (visible in dark mode) */}
        <svg
          viewBox="0 0 24 24"
          fill="none"
          aria-hidden="true"
          className={`absolute inset-0 h-[18px] w-[18px] text-sage-deep transition-all duration-500 ease-[cubic-bezier(0.22,1,0.36,1)] ${
            isDark
              ? 'scale-100 rotate-0 opacity-100 group-hover:-rotate-12'
              : 'scale-0 -rotate-90 opacity-0'
          }`}
        >
          <path
            d="M20.2 14.3A8.2 8.2 0 0 1 9.7 3.8a8.5 8.5 0 1 0 10.5 10.5Z"
            fill="currentColor"
            fillOpacity="0.2"
            stroke="currentColor"
            strokeWidth="1.75"
            strokeLinejoin="round"
          />
          <path
            d="M17.5 4.2v2.6M16.2 5.5h2.6"
            stroke="#C5A46D"
            strokeWidth="1.6"
            strokeLinecap="round"
            className={isDark ? 'origin-center animate-star-twinkle' : ''}
          />
        </svg>
      </span>
    </button>
  );
}
