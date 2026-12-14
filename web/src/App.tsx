import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Compass, Cpu, Layers, Loader2, Play, SlidersHorizontal, Zap } from "lucide-react";
import { SceneStudio } from "./scene/Studio";
import { AnimatorStage } from "./components/AnimatorStage";
import { ModuleCatalog } from "./components/ModuleCatalog";
import { PrefabFoundry } from "./components/PrefabFoundry";
import { TimelineSequencer } from "./components/TimelineSequencer";
import type {
  CatalogResponse,
  DirectResponse,
  MacroTheme,
  PrefabAsset,
  SampleScript,
  TimelineBeat,
} from "./types";

type TabMode = "SCENE" | "STAGE" | "PREFABS" | "CATALOG";

const FALLBACK_THEME: MacroTheme = {
  id: "THEME_BRASS_ARCHIVE",
  name: "黄铜穿孔档案",
  palette: {
    primary: "#d2a65a",
    secondary: "#526b77",
    background: "#151819",
    text: "#f8e8b5",
  },
  font_family: "monospace",
  base_step_fps: 15,
  max_pair_complexity: 14,
  asset: "assets/punch-card.svg",
};

const CURVE_PRESETS = [
  { id: "classic_arc", label: "起-承-转-合（75% 峰值）" },
  { id: "escalating_overload", label: "单调攀升过载" },
  { id: "pulse_wave", label: "双峰脉冲起伏" },
  { id: "flat_archival", label: "平缓档案巡检" },
];

export default function App() {
  const [tab, setTab] = useState<TabMode>(() => location.hash === "#scene" ? "SCENE" : "STAGE");
  const [initLegacy,setInitLegacy]=useState(tab!=="SCENE");
  useEffect(()=>{
    const route=()=>{
      if(location.hash==="#scene") { setTab("SCENE"); setIsPlaying(false); }
      else if(location.hash==="") { setInitLegacy(true); setTab("STAGE"); }
    };
    window.addEventListener("hashchange",route);
    return ()=>window.removeEventListener("hashchange",route);
  },[]);
  const [catalog, setCatalog] = useState<CatalogResponse | null>(null);
  const [samples, setSamples] = useState<SampleScript[]>([]);
  const [themeId, setThemeId] = useState<string>("THEME_BRASS_ARCHIVE");
  const [curvePreset, setCurvePreset] = useState<string>("classic_arc");
  const [scriptText, setScriptText] = useState<string>(
    "老钟表匠摘下目镜，揉了揉发酸的鼻梁。\n工作台上的摆轮突然卡死，发条啪地弹开半圈。\n齿轮咬合的瞬间发出刺耳金属啸叫，警示灯在黄铜壳上骤然炸亮。\n屋里重新只剩下窗外电车驶过的余音。"
  );

  const [result, setResult] = useState<DirectResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [currentTime, setCurrentTime] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [selectedBeatIdx, setSelectedBeatIdx] = useState(0);
  const [prefabs, setPrefabs] = useState<PrefabAsset[]>([]);
  const [enabledPrefabs, setEnabledPrefabs] = useState<Record<string, boolean>>({});
  const [customBackdropUrl, setCustomBackdropUrl] = useState<string | null>(null);

  const activeTheme: MacroTheme = useMemo(() => {
    return catalog?.themes.find((t) => t.id === themeId) || FALLBACK_THEME;
  }, [catalog, themeId]);

  // Apply L3 Macro Theme palette dynamically to root CSS variables
  useEffect(() => {
    const root = document.documentElement;
    const p = activeTheme.palette;
    root.style.setProperty("--cde-bg", p.background);
    root.style.setProperty("--cde-primary", p.primary);
    root.style.setProperty("--cde-secondary", p.secondary);
    root.style.setProperty("--cde-text", p.text);
    root.style.setProperty("--cde-border", `${p.primary}48`);
    root.style.setProperty("--cde-border-strong", `${p.primary}9e`);
  }, [activeTheme]);

  const fetchPrefabs = useCallback(async () => {
    try {
      const r = await fetch("/api/prefabs");
      if (r.ok) {
        const mf = await r.json();
        setPrefabs(mf.assets || []);
      }
    } catch {
      // ignore transient errors
    }
  }, []);

  const compileTimeline = useCallback(
    async (textArg?: string, themeArg?: string, curveArg?: string) => {
      const text = (textArg ?? scriptText).trim();
      if (!text) return;
      setLoading(true);
      setError(null);
      try {
        const r = await fetch("/api/direct", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            text,
            theme_id: themeArg ?? themeId,
            curve_preset: curveArg ?? curvePreset,
          }),
        });
        const data = await r.json();
        if (!r.ok) throw new Error(data.error || "导演引擎编译失败");
        setResult(data);
        setCurrentTime(0);
        setSelectedBeatIdx(0);
      } catch (err) {
        setError(err instanceof Error ? err.message : "连接后端失败");
      } finally {
        setLoading(false);
      }
    },
    [scriptText, themeId, curvePreset]
  );

  // Initial load: catalog + curated samples + first auto-compilation
  useEffect(() => {
    if(!initLegacy) return;
    let active = true;
    (async () => {
      try {
        const [catRes, sampRes] = await Promise.all([fetch("/api/catalog"), fetch("/api/samples")]);
        if (catRes.ok && active) {
          const catData: CatalogResponse = await catRes.json();
          setCatalog(catData);
          setPrefabs(catData.prefabs?.assets || []);
        }
        if (sampRes.ok && active) {
          const sampData = await sampRes.json();
          setSamples(sampData.samples || []);
        }
        if (active) {
          await compileTimeline();
        }
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "无法连接到本地推理服务 (127.0.0.1:8765)");
      }
    })();
    return () => {
      active = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initLegacy]);

  const handleTimeTick = useCallback((nextT: number, reachedEnd: boolean) => {
    setCurrentTime(nextT);
    if (reachedEnd) setIsPlaying(false);
  }, []);

  const handleSelectBeat = useCallback((beat: TimelineBeat) => {
    setSelectedBeatIdx(beat.index);
    setCurrentTime(Number((beat.start_s + beat.duration_s * 0.55).toFixed(2)));
  }, []);

  const activeBeat = useMemo(() => {
    if (!result || result.timeline.length === 0) return null;
    return (
      result.timeline.find((b) => currentTime >= b.start_s && currentTime < b.end_s) ||
      result.timeline[selectedBeatIdx] ||
      result.timeline[0]
    );
  }, [result, currentTime, selectedBeatIdx]);

  return (
    <div className="min-h-screen flex flex-col bg-[var(--cde-bg)] text-[var(--cde-text)] cde-scanlines">
      {/* Top Industrial Telemetry Header */}
      <header className="border-b border-[var(--cde-border-strong)] bg-[var(--cde-bg)] px-4 py-2.5">
        <div className="mx-auto max-w-[1600px] flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="border border-[var(--cde-primary)] bg-[var(--cde-primary)] px-2 py-1 text-xs font-black tracking-widest text-[var(--cde-bg)]">
              CDE // v2.0
            </div>
            <div>
              <h1 className="font-display text-sm md:text-base font-bold tracking-tight uppercase leading-none">
                赛博极繁差分机 · CYBER DIFFERENCE ENGINE STUDIO
              </h1>
              <div className="text-[10px] font-mono-tech text-[var(--cde-muted)] mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5">
                {tab==="SCENE" ? <span className="text-[var(--cde-primary)]">CDE.SCENE / 1 · CORE2D / 1 · 本地逐帧播放器</span> : <>
                <span className="flex items-center gap-1 text-[var(--cde-primary)]">
                  <Cpu className="h-3 w-3" />
                  BGE-SMALL-ZH INT8 ({catalog?.model.int8_size_mb ?? 23.97} MiB)
                </span>
                <span>MODULES: {catalog?.model.module_count ?? 42}</span>
                <span>PRIMITIVES: {catalog?.model.primitive_count ?? 60}</span>
                <span>PREFABS: {prefabs.length}</span>
                </>}
              </div>
            </div>
          </div>

          {/* 3 Macro Theme Switchers */}
          <div hidden={tab==="SCENE"} className="flex flex-wrap items-center gap-1.5">
            {(catalog?.themes || [FALLBACK_THEME]).map((t) => {
              const selected = t.id === themeId;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => {
                    setThemeId(t.id);
                    compileTimeline(scriptText, t.id, curvePreset);
                  }}
                  className={`flex items-center gap-1.5 border px-2.5 py-1 text-[11px] cursor-pointer ${
                    selected
                      ? "border-[var(--cde-primary)] bg-[var(--cde-primary)] text-[var(--cde-bg)] font-bold"
                      : "border-[var(--cde-border)] text-[var(--cde-muted)] hover:border-[var(--cde-primary)] hover:text-[var(--cde-text)]"
                  }`}
                >
                  <span
                    className="inline-block h-2.5 w-2.5 border border-black/40"
                    style={{ backgroundColor: t.palette.primary }}
                  />
                  {t.name}
                </button>
              );
            })}
          </div>
        </div>
      </header>

      {/* Navigation Tabs Strip */}
      <nav className="border-b border-[var(--cde-border)] bg-[var(--cde-surface)] px-4">
        <div className="mx-auto max-w-[1600px] flex flex-wrap items-center gap-1">
          {(
            [
              { id: "STAGE", label: "[01] 导演工作台 STAGE", icon: Play },
              { id: "SCENE", label: "通用 2D 导演", icon: SlidersHorizontal },
              { id: "PREFABS", label: `[02] 预制组件库 & GEMINI 桥 (${prefabs.length})`, icon: Layers },
              { id: "CATALOG", label: "[03] 42 模组相空间 CATALOG", icon: Compass },
            ] as const
          ).map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              data-testid={id==="SCENE"?"scene-mode":undefined}
              onClick={() => {
                if(id==="SCENE") setIsPlaying(false);
                else setInitLegacy(true);
                history.replaceState(null, "", location.pathname+location.search+(id==="SCENE"?"#scene":""));
                setTab(id);
              }}
              className={`flex items-center gap-2 border-b-2 px-4 py-2.5 text-xs font-mono-tech uppercase tracking-wider cursor-pointer ${
                tab === id
                  ? "border-[var(--cde-primary)] text-[var(--cde-primary)] font-bold bg-[var(--cde-bg)]"
                  : "border-transparent text-[var(--cde-muted)] hover:text-[var(--cde-text)]"
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </button>
          ))}
        </div>
      </nav>

      {/* Main Content */}
      <main className="mx-auto w-full max-w-[1600px] flex-1 p-4 space-y-4">
        <div hidden={tab!=="SCENE"}>
          <SceneStudio active={tab==="SCENE"} />
        </div>
        {tab!=="SCENE" && error && (
          <div className="border border-[#ff6755] bg-[#ff6755]/12 px-4 py-2.5 text-xs font-mono-tech text-[#ff6755]">
            [BUS_ERROR] {error}
          </div>
        )}

        {tab === "STAGE" && (
          <>
            <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
              {/* Left 4 cols: Script Input + Controls + Active Prefabs Switch */}
              <section className="xl:col-span-4 flex flex-col border border-[var(--cde-border)] bg-[var(--cde-surface)]">
                <div className="flex items-center justify-between border-b border-[var(--cde-border)] bg-[var(--cde-bg)] px-3 py-2 text-[11px] font-bold uppercase tracking-wider text-[var(--cde-primary)]">
                  <span className="flex items-center gap-1.5">
                    <SlidersHorizontal className="h-3.5 w-3.5" />[ 脚本文案输入 // BEAT SCRIPT ]
                  </span>
                  <span className="text-[10px] text-[var(--cde-muted)]">换行或标点切拍</span>
                </div>

                <div className="p-3 flex flex-col gap-3 flex-1">
                  {/* Curated Sample Chips */}
                  {samples.length > 0 && (
                    <div className="flex flex-wrap gap-1.5">
                      {samples.map((s) => (
                        <button
                          key={s.id}
                          type="button"
                          onClick={() => {
                            setScriptText(s.text);
                            setThemeId(s.theme_id);
                            compileTimeline(s.text, s.theme_id, curvePreset);
                          }}
                          className="border border-[var(--cde-border)] bg-[var(--cde-bg)] px-2 py-1 text-[10px] hover:border-[var(--cde-primary)] hover:text-[var(--cde-primary)] cursor-pointer"
                        >
                          {s.title}
                        </button>
                      ))}
                    </div>
                  )}

                  <textarea
                    rows={7}
                    value={scriptText}
                    onChange={(e) => setScriptText(e.target.value)}
                    placeholder="每行输入一个节拍句子，或粘贴完整旁白段落..."
                    className="w-full flex-1 border border-[var(--cde-border)] bg-[var(--cde-bg)] p-3 text-sm leading-relaxed text-[var(--cde-text)] focus:border-[var(--cde-primary)] focus:outline-none"
                  />

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    <div>
                      <label className="block text-[10px] uppercase text-[var(--cde-muted)] mb-1">宏观张力包络 Curve(t)</label>
                      <select
                        value={curvePreset}
                        onChange={(e) => {
                          setCurvePreset(e.target.value);
                          compileTimeline(scriptText, themeId, e.target.value);
                        }}
                        className="w-full border border-[var(--cde-border)] bg-[var(--cde-bg)] px-2 py-2 text-xs text-[var(--cde-text)] focus:outline-none"
                      >
                        {CURVE_PRESETS.map((c) => (
                          <option key={c.id} value={c.id}>
                            {c.label}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="flex items-end">
                      <button
                        type="button"
                        disabled={loading}
                        onClick={() => compileTimeline()}
                        className="w-full flex items-center justify-center gap-2 border border-[var(--cde-primary)] bg-[var(--cde-primary)] px-3 py-2 text-xs font-bold uppercase tracking-wider text-[var(--cde-bg)] hover:opacity-90 disabled:opacity-50 cursor-pointer"
                      >
                        {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Zap className="h-4 w-4" />}
                        {loading ? "推理编译中..." : "编译导演时间轴"}
                      </button>
                    </div>
                  </div>

                  {/* Quick Prefab Layer Toggles */}
                  <div className="border-t border-[var(--cde-border)] pt-2.5">
                    <div className="flex items-center justify-between text-[10px] uppercase text-[var(--cde-muted)] mb-1.5">
                      <span>已装载 Gemini 预制组件层 ({prefabs.length})</span>
                      <button
                        type="button"
                        onClick={() => setTab("PREFABS")}
                        className="text-[var(--cde-primary)] hover:underline cursor-pointer"
                      >
                        管理 / 新增 →
                      </button>
                    </div>
                    <div className="flex flex-wrap gap-1">
                      {prefabs.length === 0 ? (
                        <span className="text-[10px] text-[var(--cde-muted)]">程序化向量引擎运行中（等待预制图生成）</span>
                      ) : (
                        prefabs.map((p) => {
                          const on = enabledPrefabs[p.id] !== false;
                          return (
                            <button
                              key={p.id}
                              type="button"
                              onClick={() =>
                                setEnabledPrefabs((prev) => ({
                                  ...prev,
                                  [p.id]: prev[p.id] === false ? true : false,
                                }))
                              }
                              className={`border px-2 py-0.5 text-[10px] cursor-pointer ${
                                on
                                  ? "border-[var(--cde-primary)] bg-[var(--cde-primary)]/15 text-[var(--cde-primary)]"
                                  : "border-[var(--cde-border)] text-[var(--cde-muted)] line-through"
                              }`}
                            >
                              {p.name}
                            </button>
                          );
                        })
                      )}
                    </div>
                  </div>
                </div>
              </section>

              {/* Right 8 cols: 4-Layer Live Procedural + Prefab Animator Stage */}
              <section className="xl:col-span-8">
                <AnimatorStage
                  result={result}
                  theme={activeTheme}
                  prefabs={prefabs}
                  enabledPrefabs={enabledPrefabs}
                  currentTime={currentTime}
                  isPlaying={isPlaying}
                  onTogglePlay={() => setIsPlaying((p) => !p)}
                  onSeek={(t) => setCurrentTime(t)}
                  onTimeTick={handleTimeTick}
                  customBackdropUrl={customBackdropUrl}
                  onUploadBackdrop={(url) => setCustomBackdropUrl(url)}
                />
              </section>
            </div>

            {/* Bottom Full-Width Interactive Director Timeline Sequencer */}
            <TimelineSequencer
              result={result}
              currentTime={currentTime}
              selectedBeatIdx={activeBeat?.index ?? selectedBeatIdx}
              onSelectBeat={handleSelectBeat}
            />
          </>
        )}

        {tab === "PREFABS" && (
          <PrefabFoundry
            prefabs={prefabs}
            enabledPrefabs={enabledPrefabs}
            onTogglePrefab={(id) =>
              setEnabledPrefabs((prev) => ({ ...prev, [id]: prev[id] === false ? true : false }))
            }
            onRefreshPrefabs={fetchPrefabs}
            onUseAsBackdrop={(url) => {
              setCustomBackdropUrl(url);
              setTab("STAGE");
            }}
          />
        )}

        {tab === "CATALOG" && (
          <ModuleCatalog
            modules={catalog?.modules || []}
            groups={catalog?.groups || []}
            activeBeat={activeBeat}
          />
        )}
      </main>
    </div>
  );
}
