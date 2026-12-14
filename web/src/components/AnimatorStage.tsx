import React, { useEffect, useRef, useState } from "react";
import { Download, Pause, Play, RotateCcw, Upload, Video } from "lucide-react";
import type { DirectResponse, MacroTheme, PrefabAsset, TimelineBeat } from "../types";

interface AnimatorStageProps {
  result: DirectResponse | null;
  theme: MacroTheme;
  prefabs: PrefabAsset[];
  enabledPrefabs: Record<string, boolean>;
  currentTime: number;
  isPlaying: boolean;
  onTogglePlay: () => void;
  onSeek: (t: number) => void;
  onTimeTick: (nextT: number, reachedEnd: boolean) => void;
  customBackdropUrl: string | null;
  onUploadBackdrop: (url: string) => void;
}

const CANVAS_W = 1280;
const CANVAS_H = 720;

function hexToRgba(hex: string, alpha: number): string {
  const clean = hex.replace("#", "");
  const r = parseInt(clean.slice(0, 2), 16) || 210;
  const g = parseInt(clean.slice(2, 4), 16) || 166;
  const b = parseInt(clean.slice(4, 6), 16) || 90;
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function drawProceduralGear(
  ctx: CanvasRenderingContext2D,
  cx: number,
  cy: number,
  radius: number,
  teeth: number,
  angle: number,
  stroke: string,
  fill: string
) {
  ctx.save();
  ctx.translate(cx, cy);
  ctx.rotate(angle);
  ctx.beginPath();
  const inner = radius * 0.84;
  const outer = radius * 1.04;
  for (let i = 0; i < teeth; i++) {
    const a0 = (i / teeth) * Math.PI * 2;
    const a1 = ((i + 0.25) / teeth) * Math.PI * 2;
    const a2 = ((i + 0.55) / teeth) * Math.PI * 2;
    const a3 = ((i + 0.8) / teeth) * Math.PI * 2;
    if (i === 0) ctx.moveTo(Math.cos(a0) * inner, Math.sin(a0) * inner);
    else ctx.lineTo(Math.cos(a0) * inner, Math.sin(a0) * inner);
    ctx.lineTo(Math.cos(a1) * outer, Math.sin(a1) * outer);
    ctx.lineTo(Math.cos(a2) * outer, Math.sin(a2) * outer);
    ctx.lineTo(Math.cos(a3) * inner, Math.sin(a3) * inner);
  }
  ctx.closePath();
  ctx.fillStyle = fill;
  ctx.fill();
  ctx.strokeStyle = stroke;
  ctx.lineWidth = 1.6;
  ctx.stroke();

  // Inner hub & spokes
  ctx.beginPath();
  ctx.arc(0, 0, radius * 0.55, 0, Math.PI * 2);
  ctx.stroke();
  for (let k = 0; k < 4; k++) {
    const sa = (k / 4) * Math.PI * 2;
    ctx.beginPath();
    ctx.moveTo(Math.cos(sa) * radius * 0.16, Math.sin(sa) * radius * 0.16);
    ctx.lineTo(Math.cos(sa) * radius * 0.55, Math.sin(sa) * radius * 0.55);
    ctx.stroke();
  }
  ctx.beginPath();
  ctx.arc(0, 0, radius * 0.16, 0, Math.PI * 2);
  ctx.stroke();
  ctx.restore();
}

export const AnimatorStage: React.FC<AnimatorStageProps> = ({
  result,
  theme,
  prefabs,
  enabledPrefabs,
  currentTime,
  isPlaying,
  onTogglePlay,
  onSeek,
  onTimeTick,
  customBackdropUrl,
  onUploadBackdrop,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const imagesRef = useRef<Map<string, HTMLImageElement>>(new Map());
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [loadedVersion, setLoadedVersion] = useState(0);
  const [isRecording, setIsRecording] = useState(false);

  // Load prefab images + custom backdrop into memory cache
  useEffect(() => {
    const urls: Array<[string, string]> = prefabs.map((p) => [p.id, `${p.url}?v=${p.bytes || 1}`]);
    if (customBackdropUrl) {
      urls.push(["__custom_backdrop__", customBackdropUrl]);
    }
    let cancelled = false;
    for (const [key, url] of urls) {
      const existing = imagesRef.current.get(key);
      if (existing && existing.dataset.src === url) continue;
      const img = new Image();
      img.crossOrigin = "anonymous";
      img.dataset.src = url;
      img.onload = () => {
        if (!cancelled) {
          imagesRef.current.set(key, img);
          setLoadedVersion((v) => v + 1);
        }
      };
      img.src = url;
    }
    return () => {
      cancelled = true;
    };
  }, [prefabs, customBackdropUrl]);

  // Playback RAF loop
  const timeRef = useRef(currentTime);
  timeRef.current = currentTime;

  useEffect(() => {
    if (!isPlaying || !result || result.total_duration_s <= 0) return;
    let rafId = 0;
    let lastTs = performance.now();
    const tick = (now: number) => {
      const dt = Math.min(0.1, (now - lastTs) / 1000);
      lastTs = now;
      const next = timeRef.current + dt;
      if (next >= result.total_duration_s) {
        onTimeTick(0, true);
      } else {
        onTimeTick(next, false);
        rafId = requestAnimationFrame(tick);
      }
    };
    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [isPlaying, result, onTimeTick]);

  // Resolve active beat at currentTime
  const activeBeat: TimelineBeat | null = React.useMemo(() => {
    if (!result || result.timeline.length === 0) return null;
    const found = result.timeline.find((b) => currentTime >= b.start_s && currentTime < b.end_s);
    return found || result.timeline[result.timeline.length - 1];
  }, [result, currentTime]);

  // 4-Layer Cyber Difference Engine Canvas Render
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const pal = theme.palette;
    const stepFps = theme.base_step_fps || 15;
    // Stepped mechanical time quantization (12/15/24fps aesthetic from §4)
    const quantTime = Math.floor(currentTime * stepFps) / stepFps;

    const beat = activeBeat;
    const tension = beat ? beat.director.tension : 0.42;
    const tempo = beat ? beat.director.tempo : 0.48;
    const shotScale = beat ? beat.director.shot_scale : "MEDIUM";
    const mood = beat ? beat.director.mood : "NEUTRAL";
    const beatProgress = beat ? Math.max(0, Math.min(1, (currentTime - beat.start_s) / Math.max(0.01, beat.duration_s))) : 0;
    const gearRpm = beat && typeof beat.param_bindings["mechanism_hud.gear_rpm"] === "number"
      ? beat.param_bindings["mechanism_hud.gear_rpm"]
      : 15 + 95 * tension;
    const shakeAmp = beat && typeof beat.param_bindings["camera.shake_amp"] === "number"
      ? beat.param_bindings["camera.shake_amp"]
      : 0.02 + 0.05 * tension;
    const chromaShift = beat && typeof beat.param_bindings["post_fx.chroma_shift"] === "number"
      ? beat.param_bindings["post_fx.chroma_shift"]
      : 0.004 + 0.014 * tension;

    // Reset substrate
    ctx.save();
    ctx.fillStyle = pal.background;
    ctx.fillRect(0, 0, CANVAS_W, CANVAS_H);

    // =========================================================================
    // LAYER 1: Media Motion Slice (Camera Primitive + Stepped Ken Burns + Shake)
    // =========================================================================
    const scaleTarget =
      shotScale === "EXTREME_CLOSE_UP"
        ? 1.32
        : shotScale === "CLOSE_UP"
          ? 1.2
          : shotScale === "MEDIUM"
            ? 1.1
            : 1.02;
    const camPrim = String(beat?.module.tracks.camera?.primitive || "CAM_STATIC_HOLD");
    const punchBoost = camPrim.includes("PUNCH") || camPrim.includes("OVERLOAD") ? 0.1 * Math.sin(beatProgress * Math.PI) : 0;
    const zoom = 1.0 + (scaleTarget - 1.0) * (0.4 + 0.6 * beatProgress) + punchBoost;
    const shakeScale = tension > 0.65 ? shakeAmp * 160 * Math.exp(-beatProgress * 3.2) : shakeAmp * 20;
    const shakeX = Math.sin(quantTime * 47.3) * shakeScale;
    const shakeY = Math.cos(quantTime * 59.1) * shakeScale;
    const panX = Math.sin(quantTime * (0.4 + tempo * 1.1)) * 22;

    ctx.save();
    ctx.translate(CANVAS_W / 2 + shakeX + panX, CANVAS_H / 2 + shakeY);
    ctx.scale(zoom, zoom);

    const backdropImg =
      imagesRef.current.get("__custom_backdrop__") ||
      (enabledPrefabs["prefab_brass_archive_backdrop"] !== false
        ? imagesRef.current.get("prefab_brass_archive_backdrop")
        : undefined);

    if (backdropImg) {
      const ratio = Math.max(CANVAS_W / backdropImg.width, CANVAS_H / backdropImg.height);
      const dw = backdropImg.width * ratio;
      const dh = backdropImg.height * ratio;
      ctx.globalAlpha = 0.78;
      ctx.drawImage(backdropImg, -dw / 2, -dh / 2, dw, dh);
    } else {
      // Architectural blueprint fallback substrate
      ctx.strokeStyle = hexToRgba(pal.secondary, 0.22);
      ctx.lineWidth = 1;
      for (let x = -CANVAS_W / 2; x <= CANVAS_W / 2; x += 48) {
        ctx.beginPath();
        ctx.moveTo(x, -CANVAS_H / 2);
        ctx.lineTo(x, CANVAS_H / 2);
        ctx.stroke();
      }
      for (let y = -CANVAS_H / 2; y <= CANVAS_H / 2; y += 48) {
        ctx.beginPath();
        ctx.moveTo(-CANVAS_W / 2, y);
        ctx.lineTo(CANVAS_W / 2, y);
        ctx.stroke();
      }
    }
    ctx.restore();

    // Mood Color-Temperature Grading Wash
    ctx.save();
    if (mood === "COOL") {
      ctx.fillStyle = "rgba(38, 128, 168, 0.14)";
      ctx.fillRect(0, 0, CANVAS_W, CANVAS_H);
    } else if (mood === "WARM") {
      ctx.fillStyle = "rgba(218, 124, 42, 0.14)";
      ctx.fillRect(0, 0, CANVAS_W, CANVAS_H);
    }
    // Deep radial vignette for foreground telemetry readability
    const vig = ctx.createRadialGradient(CANVAS_W / 2, CANVAS_H / 2, 180, CANVAS_W / 2, CANVAS_H / 2, 760);
    vig.addColorStop(0, "rgba(0,0,0,0.08)");
    vig.addColorStop(1, "rgba(0,0,0,0.74)");
    ctx.fillStyle = vig;
    ctx.fillRect(0, 0, CANVAS_W, CANVAS_H);
    ctx.restore();

    // =========================================================================
    // LAYER 2: Difference Engine Mechanical Layer (Gemini Prefabs + Vectors)
    // =========================================================================
    const angularRad = (quantTime * (gearRpm / 60) * Math.PI * 2) % (Math.PI * 200);

    // 2A. Interlocking Brass Gear Cluster (Top-Right & Bottom-Left mechanical drive)
    const gearImg =
      enabledPrefabs["prefab_brass_gear_cluster"] !== false
        ? imagesRef.current.get("prefab_brass_gear_cluster")
        : undefined;

    if (gearImg) {
      ctx.save();
      ctx.globalCompositeOperation = "screen";
      ctx.globalAlpha = 0.45 + 0.35 * tension;
      ctx.translate(CANVAS_W - 155, 165);
      ctx.rotate(angularRad * 0.45);
      ctx.drawImage(gearImg, -155, -155, 310, 310);
      ctx.restore();
    } else {
      drawProceduralGear(ctx, CANVAS_W - 140, 150, 96, 18, angularRad * 0.5, pal.primary, hexToRgba(pal.primary, 0.08));
      drawProceduralGear(ctx, CANVAS_W - 245, 228, 52, 12, -angularRad * 0.75, pal.secondary, hexToRgba(pal.secondary, 0.08));
    }

    // 2B. Impact Pressure Gauge Dial (Bottom-Left) + Live Tension Needle
    const dialImg =
      enabledPrefabs["prefab_pressure_gauge_dial"] !== false
        ? imagesRef.current.get("prefab_pressure_gauge_dial")
        : undefined;
    const dialX = 128;
    const dialY = CANVAS_H - 156;
    const dialSize = 186;
    if (dialImg) {
      ctx.save();
      ctx.globalCompositeOperation = "screen";
      ctx.globalAlpha = 0.78;
      ctx.drawImage(dialImg, dialX - dialSize / 2, dialY - dialSize / 2, dialSize, dialSize);
      ctx.restore();
    } else {
      ctx.save();
      ctx.strokeStyle = pal.primary;
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(dialX, dialY, 72, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();
    }
    // Live calibrated needle sweeping from -135deg to +135deg based on tension
    ctx.save();
    ctx.translate(dialX, dialY);
    const needleAngle = (-135 + tension * 270) * (Math.PI / 180) - Math.PI / 2;
    ctx.rotate(needleAngle);
    ctx.strokeStyle = tension >= 0.72 ? "#ff6755" : pal.primary;
    ctx.lineWidth = 2.5;
    ctx.beginPath();
    ctx.moveTo(-12, 0);
    ctx.lineTo(62, 0);
    ctx.stroke();
    ctx.fillStyle = pal.text;
    ctx.beginPath();
    ctx.arc(0, 0, 5, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();

    // 2C. Scrolling Perforated Punch-Card Tape along Left Margin (driven by tempo)
    const tapeImg =
      enabledPrefabs["prefab_punch_card_tape"] !== false
        ? imagesRef.current.get("prefab_punch_card_tape")
        : undefined;
    const tapeScroll = (quantTime * (45 + tempo * 190)) % 240;
    if (tapeImg) {
      ctx.save();
      ctx.globalCompositeOperation = "lighten";
      ctx.globalAlpha = 0.34;
      ctx.beginPath();
      ctx.rect(16, 76, 76, CANVAS_H - 330);
      ctx.clip();
      ctx.translate(54, 76 - tapeScroll);
      ctx.rotate(Math.PI / 2);
      ctx.drawImage(tapeImg, 0, -40, 420, 80);
      ctx.drawImage(tapeImg, 420, -40, 420, 80);
      ctx.restore();
    } else {
      ctx.save();
      ctx.strokeStyle = hexToRgba(pal.primary, 0.5);
      ctx.strokeRect(24, 88, 34, CANVAS_H - 350);
      for (let y = 96 - (tapeScroll % 24); y < CANVAS_H - 270; y += 24) {
        if (y >= 92) {
          ctx.fillStyle = hexToRgba(pal.primary, 0.45);
          ctx.fillRect(31, y, 8, 10);
          if (((Math.floor(y / 24) + (beat?.index || 0)) % 2) === 0) {
            ctx.fillRect(43, y, 8, 10);
          }
        }
      }
      ctx.restore();
    }

    // 2D. Cold-Iron Oscilloscope CRT Reticle Plate (active in Cold Oscilloscope theme or TRACE/SUSPENSE beats)
    const oscImg =
      enabledPrefabs["prefab_oscilloscope_crt_plate"] !== false
        ? imagesRef.current.get("prefab_oscilloscope_crt_plate")
        : undefined;
    const showOsc =
      theme.id === "THEME_COLD_OSCILLOSCOPE" ||
      beat?.module.group === "SUSPENSE_HOLD" ||
      beat?.module.group === "TECHNICAL_EXPLAIN";
    if (oscImg && showOsc) {
      ctx.save();
      ctx.globalCompositeOperation = "screen";
      ctx.globalAlpha = theme.id === "THEME_COLD_OSCILLOSCOPE" ? 0.56 : 0.28;
      ctx.drawImage(oscImg, 0, 0, CANVAS_W, CANVAS_H);
      ctx.restore();
    }

    // Live Oscilloscope Waveform Ribbon (bottom-right telemetry instrument)
    ctx.save();
    const waveX = CANVAS_W - 350;
    const waveY = CANVAS_H - 165;
    const waveW = 310;
    const waveH = 74;
    ctx.fillStyle = "rgba(8, 12, 14, 0.72)";
    ctx.fillRect(waveX, waveY, waveW, waveH);
    ctx.strokeStyle = hexToRgba(pal.primary, 0.65);
    ctx.lineWidth = 1;
    ctx.strokeRect(waveX, waveY, waveW, waveH);
    ctx.beginPath();
    ctx.strokeStyle = tension > 0.72 ? "#ff6755" : pal.primary;
    ctx.lineWidth = 1.8;
    for (let px = 0; px <= waveW; px += 4) {
      const nx = px / waveW;
      const freq = 6 + tempo * 22;
      const amp = 6 + tension * 26;
      const yOff =
        Math.sin(nx * freq + quantTime * (5 + tempo * 14)) * amp * (0.4 + 0.6 * Math.sin(nx * Math.PI)) +
        Math.sin(nx * freq * 2.7 - quantTime * 11) * (amp * 0.25);
      const py = waveY + waveH / 2 + yOff;
      if (px === 0) ctx.moveTo(waveX + px, py);
      else ctx.lineTo(waveX + px, py);
    }
    ctx.stroke();
    ctx.restore();

    // 2E. Overload Aperture Shutter Plate (transition flash or HIGH_IMPACT_STRIKE / RED_TRIP)
    const shutterImg =
      enabledPrefabs["prefab_overload_shutter_plate"] !== false
        ? imagesRef.current.get("prefab_overload_shutter_plate")
        : undefined;
    const transitionFlash = beatProgress < 0.16 ? 1.0 - beatProgress / 0.16 : 0.0;
    const showShutter =
      theme.id === "THEME_RED_TRIP" || beat?.module.group === "HIGH_IMPACT_STRIKE" || transitionFlash > 0.05;
    if (shutterImg && showShutter) {
      ctx.save();
      ctx.globalCompositeOperation = "screen";
      ctx.globalAlpha = Math.min(0.85, (theme.id === "THEME_RED_TRIP" ? 0.34 : 0.18) + transitionFlash * 0.65);
      const shutterScale = 1.0 + (1.0 - transitionFlash) * 0.14;
      ctx.translate(CANVAS_W / 2, CANVAS_H / 2);
      ctx.scale(shutterScale, shutterScale);
      ctx.drawImage(shutterImg, -CANVAS_W / 2, -CANVAS_H / 2, CANVAS_W, CANVAS_H);
      ctx.restore();
    }

    // Precision Vernier Caliper Ruler along Top Edge
    ctx.save();
    ctx.strokeStyle = hexToRgba(pal.primary, 0.55);
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(32, 54);
    ctx.lineTo(CANVAS_W - 32, 54);
    ctx.stroke();
    for (let x = 32; x <= CANVAS_W - 32; x += 16) {
      const major = (x - 32) % 80 === 0;
      ctx.beginPath();
      ctx.moveTo(x, 54);
      ctx.lineTo(x, major ? 65 : 59);
      ctx.stroke();
    }
    // Playhead vernier cursor
    const totalDur = result?.total_duration_s || 1;
    const cursorX = 32 + Math.min(1, currentTime / totalDur) * (CANVAS_W - 64);
    ctx.fillStyle = pal.primary;
    ctx.fillRect(cursorX - 2, 46, 4, 22);
    ctx.restore();

    // =========================================================================
    // LAYER 3: Algorithm-Transparent Telemetry HUD & Kinetic Typewriter Subtitles
    // =========================================================================
    ctx.save();
    ctx.font = '600 13px "JetBrains Mono", monospace';
    ctx.fillStyle = pal.primary;
    const regHeader = String(beat?.param_bindings["telemetry_overlay.reg_header"] || "REG_0x00 // IDLE");
    ctx.fillText(
      `[ ${regHeader} ]  TENSION: ${tension.toFixed(2)}  TEMPO: ${tempo.toFixed(2)}  SHOT: ${shotScale}  MOOD: ${mood}`,
      32,
      36
    );

    ctx.textAlign = "right";
    ctx.fillStyle = pal.text;
    ctx.fillText(
      `${beat ? beat.module.id : "STANDBY"} // ${beat ? beat.module.group : "NO_SIGNAL"} // COST:${beat?.module.complexity_cost ?? 0} // ${stepFps}FPS`,
      CANVAS_W - 32,
      36
    );
    ctx.textAlign = "left";

    // Corner crosshair markers (+)
    ctx.strokeStyle = pal.primary;
    ctx.lineWidth = 1.5;
    const corners: Array<[number, number]> = [
      [24, 24],
      [CANVAS_W - 24, 24],
      [24, CANVAS_H - 24],
      [CANVAS_W - 24, CANVAS_H - 24],
    ];
    for (const [cx, cy] of corners) {
      ctx.beginPath();
      ctx.moveTo(cx - 8, cy);
      ctx.lineTo(cx + 8, cy);
      ctx.moveTo(cx, cy - 8);
      ctx.lineTo(cx, cy + 8);
      ctx.stroke();
    }

    // Trigger Keyword Telemetry Chips
    if (beat && beat.lexicon_hits.length > 0) {
      let tx = 112;
      const ty = 92;
      ctx.font = '600 12px "JetBrains Mono", "Noto Sans SC", monospace';
      for (const hit of beat.lexicon_hits.slice(0, 4)) {
        const label = `TOKEN:${hit.term} +${hit.weight.toFixed(2)}`;
        const tw = ctx.measureText(label).width + 16;
        ctx.fillStyle = "rgba(10, 12, 14, 0.82)";
        ctx.fillRect(tx, ty - 16, tw, 24);
        ctx.strokeStyle = pal.primary;
        ctx.strokeRect(tx, ty - 16, tw, 24);
        ctx.fillStyle = pal.primary;
        ctx.fillText(label, tx + 8, ty);
        tx += tw + 8;
      }
    }

    // Kinetic Typewriter Subtitle Bar (Bottom Center)
    if (beat) {
      const visibleChars = Math.max(1, Math.ceil(beat.text.length * Math.min(1, beatProgress * 1.45 + 0.12)));
      const shownText = beat.text.slice(0, visibleChars);
      const boxW = 780;
      const boxH = 82;
      const boxX = (CANVAS_W - boxW) / 2;
      const boxY = CANVAS_H - 116;

      ctx.fillStyle = "rgba(10, 12, 13, 0.88)";
      ctx.fillRect(boxX, boxY, boxW, boxH);
      ctx.strokeStyle = tension >= 0.72 ? "#ff6755" : pal.primary;
      ctx.lineWidth = 2;
      ctx.strokeRect(boxX, boxY, boxW, boxH);

      // Left hazard/accent bar
      ctx.fillStyle = tension >= 0.72 ? "#ff6755" : pal.primary;
      ctx.fillRect(boxX, boxY, 6, boxH);

      // Beat tag
      ctx.font = '600 11px "JetBrains Mono", monospace';
      ctx.fillStyle = pal.primary;
      ctx.fillText(
        `BEAT_${String(beat.index + 1).padStart(2, "0")} // RPM:${Math.round(gearRpm)} // CHROMA:${chromaShift.toFixed(4)}`,
        boxX + 20,
        boxY + 22
      );

      // Main subtitle text with subtle RGB chromatic aberration split when tension is high
      ctx.font = '700 24px "Noto Sans SC", "JetBrains Mono", sans-serif';
      const chromaPx = Math.round(chromaShift * 260);
      if (chromaPx >= 2) {
        ctx.fillStyle = "rgba(255, 80, 80, 0.45)";
        ctx.fillText(shownText, boxX + 20 - chromaPx, boxY + 58);
        ctx.fillStyle = "rgba(80, 235, 255, 0.45)";
        ctx.fillText(shownText, boxX + 20 + chromaPx, boxY + 58);
      }
      ctx.fillStyle = pal.text;
      ctx.fillText(shownText + (visibleChars < beat.text.length ? "▌" : ""), boxX + 20, boxY + 58);
    }
    ctx.restore();

    // =========================================================================
    // LAYER 4: Post-FX CRT Scanlines & Mechanical Halftone Overlay
    // =========================================================================
    ctx.save();
    ctx.fillStyle = "rgba(0, 0, 0, 0.16)";
    for (let y = 0; y < CANVAS_H; y += 4) {
      ctx.fillRect(0, y, CANVAS_W, 1.5);
    }
    // Flash bar on hard beat cut
    if (transitionFlash > 0.35 && tension >= 0.65) {
      ctx.fillStyle = hexToRgba(pal.primary, (transitionFlash - 0.35) * 0.28);
      ctx.fillRect(0, 0, CANVAS_W, CANVAS_H);
    }
    ctx.restore();

    ctx.restore();
  }, [activeBeat, currentTime, theme, enabledPrefabs, loadedVersion, result]);

  // Export WebM video directly from live canvas
  const handleExportVideo = () => {
    const canvas = canvasRef.current;
    if (!canvas || !result || isRecording) return;
    if (typeof MediaRecorder === "undefined") return;

    const stream = canvas.captureStream(30);
    const mime = MediaRecorder.isTypeSupported("video/webm;codecs=vp9")
      ? "video/webm;codecs=vp9"
      : "video/webm";
    const recorder = new MediaRecorder(stream, { mimeType: mime, videoBitsPerSecond: 4_500_000 });
    const chunks: BlobPart[] = [];
    recorder.ondataavailable = (ev) => {
      if (ev.data.size > 0) chunks.push(ev.data);
    };
    recorder.onstop = () => {
      const blob = new Blob(chunks, { type: "video/webm" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `cyber-difference-engine-${Date.now()}.webm`;
      a.click();
      URL.revokeObjectURL(url);
      setIsRecording(false);
    };

    setIsRecording(true);
    onSeek(0);
    if (!isPlaying) onTogglePlay();
    recorder.start();
    const stopMs = Math.ceil((result.total_duration_s + 0.15) * 1000);
    window.setTimeout(() => {
      if (recorder.state !== "inactive") recorder.stop();
    }, stopMs);
  };

  return (
    <div className="flex flex-col border border-[var(--cde-border)] bg-[var(--cde-surface)]">
      {/* Stage Top Telemetry Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--cde-border)] bg-[var(--cde-bg)] px-3 py-2 text-[11px] uppercase tracking-wider">
        <div className="flex items-center gap-3">
          <span className="font-bold text-[var(--cde-primary)]">[ 4-LAYER PROCEDURAL STAGE ]</span>
          <span className="text-[var(--cde-muted)]">
            {theme.name} ({theme.base_step_fps}FPS STEP)
          </span>
        </div>
        <div className="flex items-center gap-2">
          <input
            ref={fileInputRef}
            type="file"
            accept="image/*"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) onUploadBackdrop(URL.createObjectURL(f));
            }}
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="flex items-center gap-1.5 border border-[var(--cde-border)] px-2.5 py-1 text-[11px] hover:border-[var(--cde-primary)] hover:text-[var(--cde-primary)] cursor-pointer"
          >
            <Upload className="h-3.5 w-3.5" />
            导入底图素材
          </button>
          <button
            type="button"
            disabled={!result || isRecording}
            onClick={handleExportVideo}
            className="flex items-center gap-1.5 border border-[var(--cde-primary)] bg-[var(--cde-primary)]/15 px-2.5 py-1 text-[11px] font-semibold text-[var(--cde-primary)] hover:bg-[var(--cde-primary)] hover:text-[var(--cde-bg)] disabled:opacity-40 cursor-pointer"
          >
            {isRecording ? <Video className="h-3.5 w-3.5 animate-pulse" /> : <Download className="h-3.5 w-3.5" />}
            {isRecording ? "录制中..." : "导出 WebM 成片"}
          </button>
        </div>
      </div>

      {/* 16:9 Canvas Viewport */}
      <div className="relative aspect-video w-full bg-black overflow-hidden">
        <canvas
          ref={canvasRef}
          width={CANVAS_W}
          height={CANVAS_H}
          className="h-full w-full object-contain block"
        />
      </div>

      {/* Transport Controls */}
      <div className="flex items-center gap-3 border-t border-[var(--cde-border)] bg-[var(--cde-bg)] px-3 py-2">
        <button
          type="button"
          onClick={onTogglePlay}
          disabled={!result}
          className="flex h-8 w-8 items-center justify-center border border-[var(--cde-primary)] bg-[var(--cde-primary)] text-[var(--cde-bg)] hover:opacity-90 disabled:opacity-40 cursor-pointer"
          aria-label={isPlaying ? "暂停播放" : "开始播放"}
        >
          {isPlaying ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
        </button>
        <button
          type="button"
          onClick={() => onSeek(0)}
          disabled={!result}
          className="flex h-8 w-8 items-center justify-center border border-[var(--cde-border)] text-[var(--cde-text)] hover:border-[var(--cde-primary)] hover:text-[var(--cde-primary)] disabled:opacity-40 cursor-pointer"
          aria-label="重置到开头"
        >
          <RotateCcw className="h-3.5 w-3.5" />
        </button>

        <input
          type="range"
          min={0}
          max={result?.total_duration_s || 1}
          step={0.02}
          value={Math.min(currentTime, result?.total_duration_s || 1)}
          onChange={(e) => onSeek(parseFloat(e.target.value))}
          className="h-1.5 flex-1 accent-[var(--cde-primary)] cursor-pointer"
        />

        <div className="font-mono-tech text-xs text-[var(--cde-text)] min-w-[110px] text-right">
          {currentTime.toFixed(2)}s / {(result?.total_duration_s ?? 0).toFixed(2)}s
        </div>
      </div>
    </div>
  );
};
