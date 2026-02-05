/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./src/renderer/index.html",
    "./src/renderer/src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        display: ['"Instrument Serif"', 'Georgia', 'serif'],
        body: ['"Lexend"', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'Menlo', 'monospace'],
      },
      colors: {
        // Core surfaces
        obsidian: '#0a0a0c',
        surface: {
          DEFAULT: '#141416',
          light: '#1e1e22',
          lighter: '#28282d',
        },
        border: {
          DEFAULT: '#2a2a2e',
          light: '#38383d',
        },

        // Accent palette
        copper: {
          DEFAULT: '#c48a3f',
          dim: '#8b5e2a',
          bright: '#daa055',
          glow: 'rgba(196, 138, 63, 0.15)',
        },
        sage: {
          DEFAULT: '#4a8a7a',
          dim: '#3a6e60',
          bright: '#5ca890',
        },
        lavender: {
          DEFAULT: '#8a6b95',
          dim: '#6b5278',
          bright: '#a585b2',
        },

        // Semantic
        cream: {
          DEFAULT: '#e4dfd8',
          dim: '#8a8478',
          faint: '#5c5850',
        },
        danger: '#b55454',
        success: '#5a9e6b',
        warning: '#c9963a',

        // Legacy aliases for compatibility
        primary: '#c48a3f',
        secondary: '#4a8a7a',
        background: '#0a0a0c',
        'surface-light': '#1e1e22',
      },
      animation: {
        'fade-in': 'fadeIn 0.4s ease-out forwards',
        'slide-in-left': 'slideInLeft 0.35s ease-out forwards',
        'slide-in-right': 'slideInRight 0.35s ease-out forwards',
        'slide-down': 'slideDown 0.3s ease-out forwards',
        'glow-pulse': 'glowPulse 2s ease-in-out infinite',
      },
      keyframes: {
        fadeIn: {
          from: { opacity: '0', transform: 'translateY(6px)' },
          to: { opacity: '1', transform: 'translateY(0)' },
        },
        slideInLeft: {
          from: { opacity: '0', transform: 'translateX(-12px)' },
          to: { opacity: '1', transform: 'translateX(0)' },
        },
        slideInRight: {
          from: { opacity: '0', transform: 'translateX(12px)' },
          to: { opacity: '1', transform: 'translateX(0)' },
        },
        slideDown: {
          from: { opacity: '0', transform: 'translateY(-8px)' },
          to: { opacity: '1', transform: 'translateY(0)' },
        },
        glowPulse: {
          '0%, 100%': { opacity: '0.4' },
          '50%': { opacity: '1' },
        },
      },
    },
  },
  plugins: [],
}
