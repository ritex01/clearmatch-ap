/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        obsidian: "#09090B",
        charcoal: "#111113",
        graphite: "#18181B",
        ivory: "#FAFAFA",
        silver: "#E4E4E7",
        gold: {
          DEFAULT: "#D4AF37",
          light: "#E5C76B",
          muted: "#C5A059",
          dark: "#8A6D1C",
        },
        apGreen: "#10B981",
        apCrimson: "#E11D48",
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
        display: ["Plus Jakarta Sans", "Inter", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "monospace"],
      },
    },
  },
  plugins: [],
};
