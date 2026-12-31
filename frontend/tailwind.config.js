/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        canvas: 'rgb(var(--c-canvas) / <alpha-value>)',
        stone: 'rgb(var(--c-stone) / <alpha-value>)',
        surface: 'rgb(var(--c-surface) / <alpha-value>)',
        ink: 'rgb(var(--c-ink) / <alpha-value>)',
        muted: 'rgb(var(--c-muted) / <alpha-value>)',
        hairline: 'rgb(var(--c-hairline) / <alpha-value>)',
        sage: {
          DEFAULT: 'rgb(var(--c-sage) / <alpha-value>)',
          hover: 'rgb(var(--c-sage-hover) / <alpha-value>)',
          deep: 'rgb(var(--c-sage-deep) / <alpha-value>)',
          soft: 'rgb(var(--c-sage-soft) / <alpha-value>)',
          border: 'rgb(var(--c-sage-border) / <alpha-value>)',
        },
        bronze: {
          DEFAULT: 'rgb(var(--c-bronze) / <alpha-value>)',
          hover: 'rgb(var(--c-bronze-hover) / <alpha-value>)',
          deep: 'rgb(var(--c-bronze-deep) / <alpha-value>)',
          soft: 'rgb(var(--c-bronze-soft) / <alpha-value>)',
          border: 'rgb(var(--c-bronze-border) / <alpha-value>)',
        },
        rust: {
          DEFAULT: 'rgb(var(--c-rust) / <alpha-value>)',
          hover: 'rgb(var(--c-rust-hover) / <alpha-value>)',
          soft: 'rgb(var(--c-rust-soft) / <alpha-value>)',
          border: 'rgb(var(--c-rust-border) / <alpha-value>)',
        },
        charcoal: {
          DEFAULT: 'rgb(var(--c-charcoal) / <alpha-value>)',
          elevated: 'rgb(var(--c-charcoal-elevated) / <alpha-value>)',
          border: 'rgb(var(--c-charcoal-border) / <alpha-value>)',
          text: 'rgb(var(--c-charcoal-text) / <alpha-value>)',
          muted: 'rgb(var(--c-charcoal-muted) / <alpha-value>)',
        },
        sidebar: {
          DEFAULT: 'rgb(var(--c-sidebar) / <alpha-value>)',
          border: 'rgb(var(--c-sidebar-border) / <alpha-value>)',
          hover: 'rgb(var(--c-sidebar-hover) / <alpha-value>)',
          text: 'rgb(var(--c-sidebar-text) / <alpha-value>)',
          muted: 'rgb(var(--c-sidebar-muted) / <alpha-value>)',
        },
        forest: {
          DEFAULT: 'rgb(var(--c-forest) / <alpha-value>)',
          hover: 'rgb(var(--c-forest-hover) / <alpha-value>)',
          soft: 'rgb(var(--c-forest-soft) / <alpha-value>)',
          border: 'rgb(var(--c-forest-border) / <alpha-value>)',
        },
        gold: {
          DEFAULT: 'rgb(var(--c-bronze) / <alpha-value>)',
          deep: 'rgb(var(--c-bronze-deep) / <alpha-value>)',
          soft: 'rgb(var(--c-bronze-soft) / <alpha-value>)',
          border: 'rgb(var(--c-bronze-border) / <alpha-value>)',
        },
        'muted-sage': 'rgb(var(--c-muted-sage) / <alpha-value>)',
        success: 'rgb(var(--c-success) / <alpha-value>)',
        warning: 'rgb(var(--c-warning) / <alpha-value>)',
      },
      fontFamily: {
        display: ['Plus Jakarta Sans', 'DM Sans', 'system-ui', '-apple-system', 'sans-serif'],
        sans: ['DM Sans', 'system-ui', '-apple-system', 'BlinkMacSystemFont', 'sans-serif'],
        data: ['Plus Jakarta Sans', 'DM Sans', 'system-ui', 'sans-serif'],
      },
      boxShadow: {
        card: 'var(--shadow-card)',
        'card-hover': 'var(--shadow-card-hover)',
        popover: 'var(--shadow-popover)',
      },
      borderRadius: {
        card: '12px',
        control: '8px',
      },
      keyframes: {
        'fade-in': {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        'slide-up': {
          '0%': { opacity: '0', transform: 'translateY(6px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        'toast-in': {
          '0%': { opacity: '0', transform: 'translateY(-6px) scale(0.98)' },
          '100%': { opacity: '1', transform: 'translateY(0) scale(1)' },
        },
        'ripple-out': {
          '0%': { transform: 'scale(0.8)', opacity: '0.55' },
          '100%': { transform: 'scale(1.9)', opacity: '0' },
        },
        'star-twinkle': {
          '0%': { transform: 'scale(0) rotate(-30deg)', opacity: '0' },
          '60%': { transform: 'scale(1.15) rotate(8deg)', opacity: '1' },
          '100%': { transform: 'scale(1) rotate(0deg)', opacity: '1' },
        },
      },
      animation: {
        'fade-in': 'fade-in 180ms ease-out',
        'slide-up': 'slide-up 220ms cubic-bezier(0.16, 1, 0.3, 1)',
        'toast-in': 'toast-in 200ms cubic-bezier(0.16, 1, 0.3, 1)',
        'ripple-out': 'ripple-out 520ms cubic-bezier(0.16, 1, 0.3, 1) forwards',
        'star-twinkle': 'star-twinkle 420ms cubic-bezier(0.16, 1, 0.3, 1) forwards',
      },
    },
  },
  plugins: [],
};
