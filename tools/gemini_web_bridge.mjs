#!/usr/bin/env node
/**
 * Web Gemini Bridge (Chrome CDP) for Cyber Difference Engine Prefab Component Generation.
 *
 * Connects to the user's running Google Chrome (with chrome://inspect/#remote-debugging enabled),
 * submits art-directed prompts to https://gemini.google.com/app, downloads generated images,
 * and writes web/public/prefabs/manifest.json for the companion frontend app.
 */
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const PW_PATH =
  process.env.PLAYWRIGHT_CORE_PATH ||
  "C:\\Users\\24417\\AppData\\Roaming\\npm\\node_modules\\@playwright\\cli\\node_modules\\playwright-core";
const { chromium } = require(PW_PATH);

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "..");
const OUT_DIR = path.join(REPO_ROOT, "web", "public", "prefabs");

export const DEFAULT_PREFAB_SPECS = [
  {
    id: "prefab_brass_gear_cluster",
    name: "啮合黄铜齿轮组",
    name_en: "Interlocking Brass Gear Cluster",
    filename: "prefab_brass_gear_cluster.png",
    category: "mechanism_hud",
    theme: "THEME_BRASS_ARCHIVE",
    primitive: "HUD_INTERLOCK_GEARS_AND_CALIPER",
    blend_mode: "screen",
    aspect: "1:1",
    prompt:
      "Generate an image: Orthographic top-down macro studio shot of interlocking Babbage analytical engine brass gears, ratchet wheel, and escapement pawl mechanism isolated on a pure solid jet black #000000 background, warm antique brass #d2a65a metallic sheen, ultra sharp mechanical engineering detail, high contrast, no text, no letters, no watermark, square 1:1 composition.",
  },
  {
    id: "prefab_pressure_gauge_dial",
    name: "过载压力表盘",
    name_en: "Impact Pressure Gauge Dial",
    filename: "prefab_pressure_gauge_dial.png",
    category: "mechanism_hud",
    theme: "THEME_BRASS_ARCHIVE",
    primitive: "HUD_IMPACT_DIAL",
    blend_mode: "screen",
    aspect: "1:1",
    prompt:
      "Generate an image: Orthographic front view of a vintage industrial brass and blackened gunmetal analog mechanical pressure gauge dial with fine engraved calibration tick marks and a glowing crimson red overload danger arc on the upper right, isolated on a pure solid jet black #000000 background, ultra sharp precision instrument, no numbers, no text, no watermark, square 1:1 composition.",
  },
  {
    id: "prefab_punch_card_tape",
    name: "穿孔档案纸带",
    name_en: "Perforated Punch-Card Tape",
    filename: "prefab_punch_card_tape.png",
    category: "mechanism_hud",
    theme: "THEME_BRASS_ARCHIVE",
    primitive: "HUD_ARCHIVE_CARDS",
    blend_mode: "lighten",
    aspect: "16:9",
    prompt:
      "Generate an image: Orthographic top-down macro studio shot of a horizontal strip of dark industrial charcoal and aged antique brass Babbage perforated punch-card mechanical tape with precise rectangular data slots and round sprocket feed holes along the top and bottom edges, resting on a pure matte charcoal #151819 surface, high contrast technical blueprint lighting, no text, no watermark, 16:9 widescreen.",
  },
  {
    id: "prefab_oscilloscope_crt_plate",
    name: "冷铁示波器刻度面板",
    name_en: "Cold-Iron Oscilloscope CRT Plate",
    filename: "prefab_oscilloscope_crt_plate.png",
    category: "theme_overlay",
    theme: "THEME_COLD_OSCILLOSCOPE",
    primitive: "HUD_TRACE_LINE",
    blend_mode: "screen",
    aspect: "16:9",
    prompt:
      "Generate an image: Orthographic front view of a dark cold-iron #101821 vintage analog laboratory oscilloscope CRT screen reticle frame with crisp glowing phosphor cyan #86d9ca calibration crosshairs, fine coordinate grid ticks, and precision corner vernier markings around an otherwise clean dark center glass, industrial brutalist instrument design, no letters, no numbers, no watermark, 16:9 widescreen.",
  },
  {
    id: "prefab_overload_shutter_plate",
    name: "猩红熔断快门叶片",
    name_en: "Crimson Overload Aperture Shutter",
    filename: "prefab_overload_shutter_plate.png",
    category: "transition_fx",
    theme: "THEME_RED_TRIP",
    primitive: "HUD_ALARM_CONTACT",
    blend_mode: "screen",
    aspect: "16:9",
    prompt:
      "Generate an image: Orthographic front view of heavy blackened steel mechanical camera iris shutter blades half-open around a pure black center aperture, ringed by glowing crimson red #ff6755 warning light slits and amber #e0a349 hazard registration ticks on a dark #281719 octagonal industrial housing, sharp cyber-mechanical precision, no text, no watermark, 16:9 widescreen.",
  },
  {
    id: "prefab_brass_archive_backdrop",
    name: "黄铜差分机档案室底板",
    name_en: "Brass Difference Archive Backdrop",
    filename: "prefab_brass_archive_backdrop.png",
    category: "stage_backdrop",
    theme: "THEME_BRASS_ARCHIVE",
    primitive: "CAM_STATIC_HOLD",
    blend_mode: "normal",
    aspect: "16:9",
    prompt:
      "Generate an image: Cinematic wide architectural shot inside a dark atmospheric Babbage cyber-difference-engine mechanical archive chamber, towering brass computing drums, precision steel vernier guide rails, subtle volumetric dust shafts in deep charcoal #151819 shadows, warm antique brass #d2a65a and muted slate steel #526b77 lighting, analog 35mm film grain, no people, no text, no watermark, 16:9 widescreen.",
  },
];

function getChromeWsUrl() {
  const portFile = path.join(
    process.env.LOCALAPPDATA || "C:\\Users\\24417\\AppData\\Local",
    "Google",
    "Chrome",
    "User Data",
    "DevToolsActivePort"
  );
  if (!fs.existsSync(portFile)) {
    throw new Error(
      `DevToolsActivePort not found at ${portFile}. Enable chrome://inspect/#remote-debugging in Chrome.`
    );
  }
  const lines = fs.readFileSync(portFile, "utf-8").trim().split(/\r?\n/);
  const port = lines[0].trim();
  const wsPath = lines[1].trim();
  return `ws://localhost:${port}${wsPath}`;
}

async function extractImageBytes(page, targetSrc) {
  // Works instantaneously for same-origin blob:https://gemini.google.com/... and data: URLs,
  // plus canvas fallback for any same-origin loaded <img>.
  const b64 = await page.evaluate(async (src) => {
    const img = Array.from(document.querySelectorAll("img")).find(
      (i) => (i.currentSrc || i.src) === src && i.naturalWidth >= 384
    );
    if (!img) return null;
    if (src.startsWith("data:")) return src;
    try {
      const resp = await fetch(src);
      if (resp.ok) {
        const blob = await resp.blob();
        return await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onloadend = () => resolve(reader.result);
          reader.onerror = reject;
          reader.readAsDataURL(blob);
        });
      }
    } catch {
      // Fall through to canvas drawImage
    }
    try {
      const c = document.createElement("canvas");
      c.width = img.naturalWidth;
      c.height = img.naturalHeight;
      const ctx = c.getContext("2d");
      ctx.drawImage(img, 0, 0);
      return c.toDataURL("image/png");
    } catch {
      return null;
    }
  }, targetSrc);
  if (typeof b64 === "string" && b64.includes(",")) {
    return Buffer.from(b64.split(",")[1], "base64");
  }
  return null;
}

async function waitAndDownloadGeminiImage(page, context, outPath, timeoutMs = 140000) {
  const start = Date.now();
  let bestImgSrc = null;

  while (Date.now() - start < timeoutMs) {
    const imgInfo = await page.evaluate(() => {
      const imgs = Array.from(document.querySelectorAll("img"));
      return imgs
        .map((img) => ({
          src: img.currentSrc || img.src || "",
          w: img.naturalWidth || 0,
          h: img.naturalHeight || 0,
          alt: img.alt || "",
        }))
        .filter(
          (x) =>
            x.w >= 384 &&
            x.h >= 384 &&
            x.src &&
            !x.src.includes("googleusercontent.com/a/") &&
            !x.alt.toLowerCase().includes("avatar")
        );
    });

    if (imgInfo.length > 0) {
      const target = imgInfo[imgInfo.length - 1];
      bestImgSrc = target.src;
      await page.waitForTimeout(1200);

      // Method 1 (Primary): Direct in-page same-origin blob/canvas extraction (0.1s, full resolution, zero UI overlay)
      const buf = await extractImageBytes(page, bestImgSrc);
      if (buf && buf.length > 15000) {
        fs.writeFileSync(outPath, buf);
        return { method: `blob_extract_${target.w}x${target.h}`, bytes: buf.length, src: bestImgSrc.slice(0, 90) };
      }

      // Method 2: Authenticated top-level tab fetch for https URLs
      if (bestImgSrc.startsWith("http")) {
        const imgPage = await context.newPage();
        try {
          const resp = await imgPage.goto(bestImgSrc, { waitUntil: "load", timeout: 30000 });
          if (resp && resp.ok()) {
            const raw = await resp.body();
            if (raw.length > 15000) {
              fs.writeFileSync(outPath, raw);
              return { method: "raw_tab_fetch", bytes: raw.length, src: bestImgSrc.slice(0, 90) };
            }
          }
        } catch (err) {
          console.warn(`  [warn] Raw tab fetch error (${err.message.split("\n")[0]})`);
        } finally {
          await imgPage.close().catch(() => {});
        }
      }
    }

    await page.waitForTimeout(2000);
  }

  throw new Error(`Timed out waiting for Gemini image generation after ${timeoutMs}ms`);
}

async function generateOne(page, context, spec) {
  const outPath = path.join(OUT_DIR, spec.filename);
  if (fs.existsSync(outPath) && fs.statSync(outPath).size > 20000 && !process.argv.includes("--force")) {
    console.log(`[skip] ${spec.id} already exists (${fs.statSync(outPath).size} bytes)`);
    return { ...spec, status: "cached", bytes: fs.statSync(outPath).size };
  }

  console.log(`\n[gen] ${spec.id} (${spec.name}) -> navigating to fresh Gemini chat...`);
  await page.goto("https://gemini.google.com/app", { waitUntil: "domcontentloaded", timeout: 45000 });
  const textbox = page.locator('div[role="textbox"], rich-textarea [contenteditable="true"]').first();
  await textbox.waitFor({ state: "visible", timeout: 30000 });
  await page.waitForTimeout(1000);

  await textbox.click();
  await textbox.fill(spec.prompt);
  await page.waitForTimeout(500);

  const sendBtn = page.locator('button[aria-label*="Send" i], button[aria-label*="发送" i], button.send-button').first();
  if (await sendBtn.isVisible().catch(() => false)) {
    await sendBtn.click();
  } else {
    await page.keyboard.press("Enter");
  }

  console.log(`  prompt submitted, waiting for web Gemini image...`);
  const res = await waitAndDownloadGeminiImage(page, context, outPath, 110000);
  console.log(`  [ok] saved ${spec.filename} (${(res.bytes / 1024).toFixed(1)} KB via ${res.method})`);
  return { ...spec, status: "generated", bytes: res.bytes, method: res.method };
}

async function main() {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const wsUrl = getChromeWsUrl();
  console.log(`[bridge] Connecting to Chrome CDP: ${wsUrl}`);
  console.log(`[bridge] If Chrome shows an "Allow remote debugging?" dialog, click Allow once...`);
  const browser = await chromium.connectOverCDP(wsUrl, { timeout: 120000 });
  const context = browser.contexts()[0];

  // Reuse an idle blank /app tab if one exists, otherwise open a clean tab
  let page = context.pages().find((p) => p.url() === "https://gemini.google.com/app");
  let createdTab = false;
  if (!page) {
    page = await context.newPage();
    createdTab = true;
  }

  // Optional single-prompt CLI mode: --id foo --prompt "..."
  const idIdx = process.argv.indexOf("--id");
  const promptIdx = process.argv.indexOf("--prompt");
  let specs = DEFAULT_PREFAB_SPECS;
  if (idIdx !== -1 && promptIdx !== -1) {
    const customId = process.argv[idIdx + 1];
    const customPrompt = process.argv[promptIdx + 1];
    specs = [
      {
        id: customId,
        name: customId,
        name_en: customId,
        filename: `${customId}.png`,
        category: "custom_bridge",
        theme: "THEME_BRASS_ARCHIVE",
        primitive: "CUSTOM",
        blend_mode: "screen",
        aspect: "1:1",
        prompt: customPrompt,
      },
    ];
  }

  const results = [];
  try {
    for (const spec of specs) {
      try {
        const r = await generateOne(page, context, spec);
        results.push(r);
      } catch (err) {
        console.error(`  [fail] ${spec.id}: ${err.message}`);
        results.push({ ...spec, status: "failed", error: err.message });
      }
    }
  } finally {
    if (createdTab) {
      await page.close().catch(() => {});
    }
    await browser.close().catch(() => {});
  }

  const manifestPath = path.join(OUT_DIR, "manifest.json");
  const existing = fs.existsSync(manifestPath)
    ? JSON.parse(fs.readFileSync(manifestPath, "utf-8"))
    : { generated_by: "web_gemini_chrome_cdp_bridge", assets: [] };
  const byId = new Map(existing.assets.map((a) => [a.id, a]));
  for (const r of results) {
    if (r.status === "generated" || r.status === "cached") {
      byId.set(r.id, {
        id: r.id,
        name: r.name,
        name_en: r.name_en,
        url: `/prefabs/${r.filename}`,
        filename: r.filename,
        category: r.category,
        theme: r.theme,
        primitive: r.primitive,
        blend_mode: r.blend_mode,
        aspect: r.aspect,
        bytes: r.bytes,
        prompt: r.prompt,
      });
    }
  }
  const manifest = {
    generated_by: "web_gemini_chrome_cdp_bridge",
    updated_at: new Date().toISOString(),
    assets: Array.from(byId.values()),
  };
  fs.writeFileSync(manifestPath, JSON.stringify(manifest, null, 2) + "\n", "utf-8");
  console.log(`\n[bridge] Done! ${manifest.assets.length} prefab assets recorded in ${manifestPath}`);
}

main().catch((err) => {
  console.error("[bridge] Fatal:", err);
  process.exit(1);
});
