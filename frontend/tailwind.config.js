/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#1d2c27",
        paper: "#f5f6f2",
        moss: "#385d48",
        lime: "#c5e36c",
      },
    },
  },
  plugins: [],
};
