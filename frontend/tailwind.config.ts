import type { Config } from "tailwindcss";
import animate from "tailwindcss-animate";

const config: Config = {
  darkMode: ["class"],
  content: [
    "./pages/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./app/**/*.{ts,tsx}",
    "./src/**/*.{ts,tsx}",
  ],
  theme: {
    container: {
      center: true,
      padding: "2rem",
      screens: { "2xl": "1400px" },
    },
    extend: {
      // ── MERIDIAN colour palette ──────────────────────────────────────────
      colors: {
        void:   "#030108",
        abyss:  "#06021a",
        nebula: "#0d0428",
        surface: "#0b1220",
        panel: "#111a2e",

        // Accent colours (raw hex for arbitrary use)
        "cyan-glow":   "#4ff8e8",
        "warm-glow":   "#ff6b4a",
        "purple-glow": "#a855f7",

        // Medallion layer colours
        bronze: {
          DEFAULT: "#cd7f32",
          light:   "#e89a5a",
          dark:    "#a86628",
        },
        silver: {
          DEFAULT: "#c0c0dc",
          light:   "#d8d8f0",
          dark:    "#a0a0c0",
        },
        gold: {
          DEFAULT: "#fbbf24",
          light:   "#fde68a",
          dark:    "#d97706",
        },

        // shadcn/Radix CSS variable bridge
        border:      "hsl(var(--border))",
        input:       "hsl(var(--input))",
        ring:        "hsl(var(--ring))",
        background:  "hsl(var(--background))",
        foreground:  "hsl(var(--foreground))",
        primary: {
          DEFAULT:    "hsl(var(--primary))",
          foreground: "hsl(var(--primary-foreground))",
        },
        secondary: {
          DEFAULT:    "hsl(var(--secondary))",
          foreground: "hsl(var(--secondary-foreground))",
        },
        destructive: {
          DEFAULT:    "hsl(var(--destructive))",
          foreground: "hsl(var(--destructive-foreground))",
        },
        muted: {
          DEFAULT:    "hsl(var(--muted))",
          foreground: "hsl(var(--muted-foreground))",
        },
        accent: {
          DEFAULT:    "hsl(var(--accent))",
          foreground: "hsl(var(--accent-foreground))",
        },
        popover: {
          DEFAULT:    "hsl(var(--popover))",
          foreground: "hsl(var(--popover-foreground))",
        },
        card: {
          DEFAULT:    "hsl(var(--card))",
          foreground: "hsl(var(--card-foreground))",
        },
      },

      // ── MERIDIAN typography ──────────────────────────────────────────────
      fontFamily: {
        display: ["Syne", "sans-serif"],
        mono:    ["DM Mono", "monospace"],
        serif:   ["Instrument Serif", "serif"],
        sans:    ["DM Mono", "monospace"],       // default body
      },

      // ── Animations ───────────────────────────────────────────────────────
      keyframes: {
        "accordion-down": { from: { height: "0" }, to: { height: "var(--radix-accordion-content-height)" } },
        "accordion-up":   { from: { height: "var(--radix-accordion-content-height)" }, to: { height: "0" } },
        "pulse-glow": {
          "0%, 100%": { opacity: "0.6", boxShadow: "0 0 10px rgba(79,248,232,0.2)" },
          "50%":      { opacity: "1",   boxShadow: "0 0 30px rgba(79,248,232,0.5)" },
        },
        "scan": {
          "0%":   { transform: "translateY(-100%)" },
          "100%": { transform: "translateY(100vh)" },
        },
        "fade-in": {
          from: { opacity: "0", transform: "translateY(8px)" },
          to:   { opacity: "1", transform: "translateY(0)" },
        },
        "spin-slow": {
          from: { transform: "rotate(0deg)" },
          to:   { transform: "rotate(360deg)" },
        },
      },
      animation: {
        "accordion-down": "accordion-down 0.2s ease-out",
        "accordion-up":   "accordion-up 0.2s ease-out",
        "pulse-glow":     "pulse-glow 2s ease-in-out infinite",
        "fade-in":        "fade-in 0.4s ease-out",
        "spin-slow":      "spin-slow 3s linear infinite",
      },

      // ── Glass morphism backgrounds ────────────────────────────────────────
      backgroundImage: {
        "glass":         "linear-gradient(135deg, rgba(79,248,232,0.04) 0%, rgba(168,85,247,0.04) 100%)",
        "glass-hover":   "linear-gradient(135deg, rgba(79,248,232,0.08) 0%, rgba(168,85,247,0.08) 100%)",
        "void-gradient": "radial-gradient(ellipse 80% 80% at 50% -20%, rgba(79,248,232,0.08) 0%, transparent 50%)",
      },

      borderRadius: {
        lg: "var(--radius)",
        md: "calc(var(--radius) - 2px)",
        sm: "calc(var(--radius) - 4px)",
      },
    },
  },
  plugins: [animate],
};

export default config;
