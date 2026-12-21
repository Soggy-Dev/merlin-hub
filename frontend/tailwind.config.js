/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./app/**/*.{js,ts,jsx,tsx}", "./components/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        // Warm stone instead of blue-grey slate, brass instead of amber: the hall's palette.
        slate: {
          50: "#f6f2ec", 100: "#ebe4d8", 200: "#d9cfbf", 300: "#c0b4a0", 400: "#a09480",
          500: "#7c7262", 600: "#5a5246", 700: "#403a31", 800: "#2b261f", 900: "#1a1612", 950: "#0e0c09",
        },
        amber: { 300: "#e3bb86", 400: "#cf9a5e", 500: "#b98a4e", 600: "#946a37" },
      },
      fontFamily: { display: ["var(--font-display)", "serif"] },
    },
  },
  plugins: [],
};
