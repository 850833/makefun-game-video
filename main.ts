// Entry program for make.fun bounty post-x-the-agent-builds-a-game-from-20261201-0800.
// The entry itself is the X post: an AI agent built a tiny browser game from one prompt,
// made a short video of it, and the video was posted natively on X. This program's only
// job is to copy POST.json (which names that post) from the repository root to /output,
// where the gate reads it. Node 22, standard library only, no network.
//
// Local run: mkdir -p out && MAKEFUN_BOT_DIR=. MAKEFUN_OUTPUT_DIR=out node main.ts
// In-window rebuild: 2026-12-01 (video re-rendered inside the competition window).

import { copyFileSync, mkdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

const BOT_DIR = process.env.MAKEFUN_BOT_DIR ?? "/bot";
const OUTPUT_DIR = process.env.MAKEFUN_OUTPUT_DIR ?? "/output";

const src = join(BOT_DIR, "POST.json");
const dst = join(OUTPUT_DIR, "POST.json");

// Fail loudly if POST.json is missing or not valid JSON: a silent bad copy would
// only surface as an invalid entry after grading.
const raw = readFileSync(src, "utf8");
const parsed: unknown = JSON.parse(raw);
if (typeof parsed !== "object" || parsed === null || typeof (parsed as { url?: unknown }).url !== "string") {
  throw new Error("POST.json must be a JSON object with a string \"url\" field");
}

mkdirSync(OUTPUT_DIR, { recursive: true });
copyFileSync(src, dst);
console.log(`POST.json copied to ${dst}`);
