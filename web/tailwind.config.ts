import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    fontFamily: {
      sans: ["var(--font-sans)"],
      mono: ["var(--font-mono)"],
    },
    fontSize: {
      xs: ["var(--text-xs)", { lineHeight: "1rem" }],
      sm: ["var(--text-sm)", { lineHeight: "1.25rem" }],
      base: ["var(--text-base)", { lineHeight: "1.5rem" }],
      lg: ["var(--text-lg)", { lineHeight: "1.75rem" }],
      xl: ["var(--text-xl)", { lineHeight: "1.75rem" }],
      "2xl": ["var(--text-2xl)", { lineHeight: "2rem" }],
    },
    colors: {
      white: "var(--color-white)",
      gray: {
        50: "var(--color-gray-50)",
        100: "var(--color-gray-100)",
        200: "var(--color-gray-200)",
        300: "var(--color-gray-300)",
        400: "var(--color-gray-400)",
        500: "var(--color-gray-500)",
        600: "var(--color-gray-600)",
        700: "var(--color-gray-700)",
        800: "var(--color-gray-800)",
        900: "var(--color-gray-900)",
      },
      accent: {
        DEFAULT: "var(--color-accent)",
        hover: "var(--color-accent-hover)",
        subtle: "var(--color-accent-subtle)",
      },
      error: "var(--color-error)",
      success: "var(--color-success)",
      transparent: "transparent",
      current: "currentColor",
    },
    spacing: {
      0: "0px",
      1: "var(--space-1)",
      2: "var(--space-2)",
      3: "var(--space-3)",
      4: "var(--space-4)",
      5: "var(--space-5)",
      6: "var(--space-6)",
      8: "var(--space-8)",
      12: "var(--space-12)",
    },
    borderRadius: {
      none: "0px",
      sm: "var(--radius-sm)",
      DEFAULT: "var(--radius-md)",
      md: "var(--radius-md)",
      lg: "var(--radius-lg)",
      full: "9999px",
    },
    maxWidth: {
      content: "var(--max-width-content)",
      full: "100%",
    },
    extend: {},
  },
  plugins: [],
};

export default config;
