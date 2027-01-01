import type { Config } from "tailwindcss";

// The theme is replaced, not extended: only tokens from styles/tokens.css exist,
// so components cannot reach for raw colours or arbitrary sizes (ADR 0009).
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
      sm: ["var(--text-sm)", { lineHeight: "1.375rem" }],
      base: ["var(--text-base)", { lineHeight: "1.625rem" }],
      lg: ["var(--text-lg)", { lineHeight: "1.75rem" }],
      xl: ["var(--text-xl)", { lineHeight: "1.875rem" }],
      "2xl": ["var(--text-2xl)", { lineHeight: "2.25rem" }],
      "3xl": ["var(--text-3xl)", { lineHeight: "2.625rem" }],
    },
    colors: {
      ground: "var(--color-ground)",
      surface: {
        DEFAULT: "var(--color-surface)",
        hover: "var(--color-surface-hover)",
        strong: "var(--color-surface-strong)",
        raised: "var(--color-surface-raised)",
      },
      line: {
        DEFAULT: "var(--color-line)",
        strong: "var(--color-line-strong)",
      },
      ink: {
        DEFAULT: "var(--color-ink)",
        soft: "var(--color-ink-soft)",
        muted: "var(--color-ink-muted)",
        faint: "var(--color-ink-faint)",
      },
      cream: {
        DEFAULT: "var(--color-cream)",
        hover: "var(--color-cream-hover)",
        on: "var(--color-on-cream)",
      },
      teal: {
        DEFAULT: "var(--color-teal)",
        subtle: "var(--color-teal-subtle)",
      },
      orange: {
        DEFAULT: "var(--color-orange)",
        text: "var(--color-orange-text)",
        subtle: "var(--color-orange-subtle)",
        line: "var(--color-orange-line)",
      },
      error: {
        DEFAULT: "var(--color-error)",
        subtle: "var(--color-error-subtle)",
      },
      success: "var(--color-success)",
      mark: {
        orange: "var(--color-mark-orange)",
        teal: "var(--color-mark-teal)",
        cream: "var(--color-mark-cream)",
      },
      paper: "var(--color-paper)",
      crop: "var(--color-crop-veil)",
      gel: {
        shine: "var(--color-gel-shine)",
      },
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
      10: "var(--space-10)",
      12: "var(--space-12)",
      16: "var(--space-16)",
    },
    borderRadius: {
      none: "0px",
      sm: "var(--radius-sm)",
      DEFAULT: "var(--radius-md)",
      md: "var(--radius-md)",
      lg: "var(--radius-lg)",
      xl: "var(--radius-xl)",
      full: "9999px",
    },
    maxWidth: {
      content: "var(--max-width-content)",
      page: "var(--max-width-page)",
      reader: "var(--max-width-reader)",
      panel: "calc(100vw - 2 * var(--space-5))",
      full: "100%",
    },
    boxShadow: {
      none: "none",
      page: "var(--shadow-page)",
      panel: "var(--shadow-panel)",
    },
    transitionDuration: {
      DEFAULT: "var(--duration-base)",
      fast: "var(--duration-fast)",
    },
    transitionTimingFunction: {
      DEFAULT: "var(--ease-out)",
    },
    width: ({ theme }) => ({
      ...theme("spacing"),
      drawer: "var(--width-drawer)",
      panel: "var(--width-panel)",
      full: "100%",
      auto: "auto",
      px: "1px",
    }),
    extend: {},
  },
  plugins: [],
};

export default config;
