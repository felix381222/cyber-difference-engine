import React, { useState } from "react";
import { Eye, EyeOff, Layers, Loader2, RefreshCw, Sparkles, Terminal } from "lucide-react";
import type { PrefabAsset } from "../types";

interface PrefabFoundryProps {
  prefabs: PrefabAsset[];
  enabledPrefabs: Record<string, boolean>;
  onTogglePrefab: (id: string) => void;
  onRefreshPrefabs: () => Promise<void>;
  onUseAsBackdrop: (url: string) => void;
}

const BRIDGE_PRESETS = [
  {
    id: "prefab_vernier_caliper_bar",
    label: "黄铜游标卡尺",
    prompt:
      "Generate an image: Orthographic front view of a precision antique brass vernier caliper measurement rail with fine millimeter engraved ticks isolated on a pure solid jet black #000000 background, warm #d2a65a metallic highlights, no numbers, no watermark, 16:9 widescreen.",
  },
  {
    id: "prefab_vacuum_tube_bank",
    label: "冷铁辉光管阵列",
    prompt:
      "Generate an image: Orthographic front view of a row of industrial cyber-mechanical nixie vacuum tubes glowing pale cyan #86d9ca inside blackened steel wire cages on pure black #000000 background, sharp industrial photography, no watermark, 16:9 widescreen.",
  },
  {
    id: "prefab_circuit_logic_gate",
    label: "机械逻辑连杆矩阵",
    prompt:
      "Generate an image: Orthographic top-down macro blueprint of antique brass mechanical logic gate levers, cam shafts, and spring-loaded copper relays on pure solid black #000000 background, high contrast technical photography, no text, no watermark, 1:1 square.",
  },
];

export const PrefabFoundry: React.FC<PrefabFoundryProps> = ({
  prefabs,
  enabledPrefabs,
  onTogglePrefab,
  onRefreshPrefabs,
  onUseAsBackdrop,
}) => {
  const [customId, setCustomId] = useState("prefab_vernier_caliper_bar");
  const [customPrompt, setCustomPrompt] = useState(BRIDGE_PRESETS[0].prompt);
  const [generating, setGenerating] = useState(false);
  const [bridgeMsg, setBridgeMsg] = useState<string | null>(null);
  const [bridgeErr, setBridgeErr] = useState<string | null>(null);
  const [filterCat, setFilterCat] = useState<string>("ALL");

  const categories = ["ALL", ...Array.from(new Set(prefabs.map((p) => p.category)))];
  const visible = filterCat === "ALL" ? prefabs : prefabs.filter((p) => p.category === filterCat);

  const handleBridgeGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!customId.trim() || !customPrompt.trim() || generating) return;
    setGenerating(true);
    setBridgeErr(null);
    setBridgeMsg("正在通过 Chrome 网页版 Gemini 桥提交生图任务（如 Chrome 弹出调试授权请点允许）...");
    try {
      const resp = await fetch("/api/bridge/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: customId.trim(), prompt: customPrompt.trim() }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        setBridgeErr(data.error || "生图桥调用失败");
        setBridgeMsg(null);
      } else {
        setBridgeMsg(`已通过网页版 Gemini 桥生成并登记组件：${data.url}`);
        await onRefreshPrefabs();
      }
    } catch (err) {
      setBridgeErr(err instanceof Error ? err.message : "网络错误");
      setBridgeMsg(null);
    } finally {
      setGenerating(false);
    }
  };

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
      {/* Left 8 cols: Prefabricated Component Grid */}
      <div className="xl:col-span-8 flex flex-col border border-[var(--cde-border)] bg-[var(--cde-surface)]">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--cde-border)] bg-[var(--cde-bg)] px-4 py-3">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-[var(--cde-primary)]">
            <Layers className="h-4 w-4" />
            <span>[ 预制视觉组件库 // PREFAB FOUNDRY ({prefabs.length}) ]</span>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            {categories.map((cat) => (
              <button
                key={cat}
                type="button"
                onClick={() => setFilterCat(cat)}
                className={`border px-2 py-0.5 text-[10px] uppercase cursor-pointer ${
                  filterCat === cat
                    ? "border-[var(--cde-primary)] bg-[var(--cde-primary)] text-[var(--cde-bg)] font-bold"
                    : "border-[var(--cde-border)] text-[var(--cde-muted)] hover:text-[var(--cde-text)]"
                }`}
              >
                {cat}
              </button>
            ))}
            <button
              type="button"
              onClick={() => onRefreshPrefabs()}
              className="flex items-center gap-1 border border-[var(--cde-border)] px-2 py-0.5 text-[10px] hover:border-[var(--cde-primary)] hover:text-[var(--cde-primary)] cursor-pointer"
            >
              <RefreshCw className="h-3 w-3" />
              刷新
            </button>
          </div>
        </div>

        {visible.length === 0 ? (
          <div className="p-8 text-xs text-[var(--cde-muted)] font-mono-tech">
            当前暂无已落盘的预制组件图片。请运行网页版 Gemini 桥生成预制资产，或在右侧面板提交生图提示词。
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-px bg-[var(--cde-border)]">
            {visible.map((asset) => {
              const isEnabled = enabledPrefabs[asset.id] !== false;
              return (
                <div key={asset.id} className="flex flex-col bg-[var(--cde-bg)] p-3.5">
                  <div className="flex items-start justify-between gap-2 mb-2">
                    <div className="min-w-0 flex-1">
                      <div className="text-xs font-bold text-[var(--cde-text)] truncate">{asset.name}</div>
                      <div className="text-[10px] font-mono-tech text-[var(--cde-muted)] truncate" title={`${asset.id} · ${asset.primitive}`}>
                        {asset.id} · {asset.primitive}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => onTogglePrefab(asset.id)}
                      className={`shrink-0 whitespace-nowrap flex items-center gap-1 border px-2 py-1 text-[10px] uppercase cursor-pointer ${
                        isEnabled
                          ? "border-[var(--cde-primary)] bg-[var(--cde-primary)]/15 text-[var(--cde-primary)]"
                          : "border-[var(--cde-border)] text-[var(--cde-muted)]"
                      }`}
                    >
                      {isEnabled ? <Eye className="h-3 w-3" /> : <EyeOff className="h-3 w-3" />}
                      {isEnabled ? "舞台启用" : "已停用"}
                    </button>
                  </div>

                  <div className="relative aspect-video w-full border border-[var(--cde-border)] bg-black overflow-hidden mb-2.5 cde-blueprint-grid">
                    <img
                      src={`${asset.url}?v=${asset.bytes || 1}`}
                      alt={asset.name}
                      className="h-full w-full object-contain"
                      style={{ mixBlendMode: asset.blend_mode === "normal" ? "normal" : "screen" }}
                    />
                    <div className="absolute bottom-1.5 right-1.5 bg-black/80 border border-[var(--cde-border)] px-1.5 py-0.5 text-[9px] font-mono-tech text-[var(--cde-primary)]">
                      BLEND:{asset.blend_mode.toUpperCase()} · {asset.bytes ? `${(asset.bytes / 1024).toFixed(0)}KB` : "PNG"}
                    </div>
                  </div>

                  <div className="flex items-center justify-between gap-2 text-[10px] text-[var(--cde-muted)] mb-2">
                    <span className="border border-[var(--cde-border)] px-1.5 py-0.5">{asset.theme}</span>
                    <button
                      type="button"
                      onClick={() => onUseAsBackdrop(asset.url)}
                      className="underline decoration-dotted hover:text-[var(--cde-primary)] cursor-pointer"
                    >
                      设为舞台 Layer1 底图
                    </button>
                  </div>
                  <p className="text-[10px] text-[var(--cde-muted)] line-clamp-2 leading-relaxed font-mono-tech">
                    {asset.prompt}
                  </p>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Right 4 cols: Live Chrome Web Gemini Bridge Generator */}
      <div className="xl:col-span-4 flex flex-col border border-[var(--cde-border)] bg-[var(--cde-surface)]">
        <div className="border-b border-[var(--cde-border)] bg-[var(--cde-bg)] px-4 py-3 text-xs font-bold uppercase tracking-wider text-[var(--cde-primary)] flex items-center gap-2">
          <Sparkles className="h-4 w-4" />
          <span>[ 网页版 GEMINI 生图桥 // CHROME CDP ]</span>
        </div>

        <form onSubmit={handleBridgeGenerate} className="flex flex-col gap-3 p-4 text-xs">
          <div className="border border-[var(--cde-border)] bg-[var(--cde-bg)] p-2.5 text-[11px] text-[var(--cde-muted)] leading-relaxed">
            通过本地 Chrome CDP 桥（<code className="text-[var(--cde-primary)]">tools/gemini_web_bridge.mjs</code>）直接调用已登录的{" "}
            <code className="text-[var(--cde-text)]">gemini.google.com</code> 生成新预制视觉组件并自动登记至前端资产清单。
          </div>

          <div>
            <div className="text-[10px] uppercase text-[var(--cde-muted)] mb-1.5">快速组件配方</div>
            <div className="flex flex-wrap gap-1.5">
              {BRIDGE_PRESETS.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => {
                    setCustomId(p.id);
                    setCustomPrompt(p.prompt);
                  }}
                  className="border border-[var(--cde-border)] bg-[var(--cde-bg)] px-2 py-1 text-[10px] hover:border-[var(--cde-primary)] hover:text-[var(--cde-primary)] cursor-pointer"
                >
                  + {p.label}
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-[10px] uppercase text-[var(--cde-muted)] mb-1">组件 ID（文件名）</label>
            <input
              type="text"
              value={customId}
              onChange={(e) => setCustomId(e.target.value)}
              className="w-full border border-[var(--cde-border)] bg-[var(--cde-bg)] px-2.5 py-2 font-mono-tech text-xs text-[var(--cde-text)] focus:border-[var(--cde-primary)] focus:outline-none"
              placeholder="prefab_custom_gear"
            />
          </div>

          <div>
            <label className="block text-[10px] uppercase text-[var(--cde-muted)] mb-1">Gemini 网页版生图提示词</label>
            <textarea
              rows={6}
              value={customPrompt}
              onChange={(e) => setCustomPrompt(e.target.value)}
              className="w-full border border-[var(--cde-border)] bg-[var(--cde-bg)] p-2.5 font-mono-tech text-[11px] leading-relaxed text-[var(--cde-text)] focus:border-[var(--cde-primary)] focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={generating}
            className="flex items-center justify-center gap-2 border border-[var(--cde-primary)] bg-[var(--cde-primary)] px-4 py-2.5 text-xs font-bold uppercase tracking-wider text-[var(--cde-bg)] hover:opacity-90 disabled:opacity-50 cursor-pointer"
          >
            {generating ? <Loader2 className="h-4 w-4 animate-spin" /> : <Terminal className="h-4 w-4" />}
            {generating ? "正在调用网页版 Gemini 生图..." : "通过网页版 Gemini 桥生成组件"}
          </button>

          {bridgeMsg && (
            <div className="border border-[#86d9ca] bg-[#86d9ca]/10 p-2.5 text-[11px] text-[#86d9ca] font-mono-tech">
              {bridgeMsg}
            </div>
          )}
          {bridgeErr && (
            <div className="border border-[#ff6755] bg-[#ff6755]/10 p-2.5 text-[11px] text-[#ff6755] font-mono-tech">
              ERROR: {bridgeErr}
            </div>
          )}
        </form>
      </div>
    </div>
  );
};
