// Copies the PDF.js worker into public/ so it is served as a static file (ADR 0010).
// Bundling it through webpack breaks the production build (the minifier cannot
// handle the worker's ES module syntax). Runs before `dev` and `build`, so the
// copy always matches the installed pdfjs-dist version; the copy is git-ignored.
import { copyFileSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const source = require.resolve("pdfjs-dist/build/pdf.worker.min.mjs");
const targetDir = join(dirname(fileURLToPath(import.meta.url)), "..", "public", "pdfjs");
mkdirSync(targetDir, { recursive: true });
copyFileSync(source, join(targetDir, "pdf.worker.min.mjs"));
