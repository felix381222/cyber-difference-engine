import React, { useMemo, useState } from "react";
import { Compass, Search } from "lucide-react";
import type { DirectorModule, TimelineBeat } from "../types";

interface ModuleCatalogProps {
  modules: DirectorModule[];
  groups: string[];
  activeBeat: TimelineBeat | null;
}

const GROUP_COLORS: Record<string, string> = {
  HIGH_IMPACT_STRIKE: "#ff6755",
  SUSPENSE_HOLD: "#e0a349",
  DISCOVERY_REVEAL: "#d2a65a",
  CONTINUOUS_FLOW: "#86d9ca",
  TECHNICAL_EXPLAIN: "#697d9d",
  LIVELY_PULSE: "#9be564",
  WIDE_BREATHER: "#7aa2c4",
};

export const ModuleCatalog: React.FC<ModuleCatalogProps> = ({ modules, groups, activeBeat }) => {
  const [groupFilter, setGroupFilter] = useState<string>("ALL");
  const [query, setQuery] = useState("");

  const filtered = useMemo(() => {
    return modules.filter((m) => {
      if (groupFilter !== "ALL" && m.group !== groupFilter) return false;
      if (!query.trim()) return true;
      const q = query.toLowerCase();
      return (
        m.id.toLowerCase().includes(q) ||
        m.semantic_anchor.toLowerCase().includes(q) ||
        m.trigger_keywords.some((k) => k.toLowerCase().includes(q))
      );
    });
  }, [modules, groupFilter, query]);

  return (
    <div className="grid grid-cols-1 xl:grid-cols-12 gap-4">
      {/* Left 5 cols: 2D Tension x Tempo Phase Space Map */}
      <div className="xl:col-span-5 border border-[var(--cde-border)] bg-[var(--cde-surface)] flex flex-col">
        <div className="border-b border-[var(--cde-border)] bg-[var(--cde-bg)] px-4 py-3 text-xs font-bold uppercase tracking-wider text-[var(--cde-primary)] flex items-center gap-2">
          <Compass className="h-4 w-4" />
          <span>[ 42 模组全域相空间 // TENSION × TEMPO ]</span>
        </div>
        <div className="p-4 bg-[var(--cde-bg)]/60 flex-1 flex flex-col justify-between">
          <svg viewBox="0 0 420 420" className="w-full max-w-[440px] mx-auto block border border-[var(--cde-border)] bg-[#0b0e10]">
            {/* Grid lines */}
            {[0.25, 0.5, 0.75].map((v) => {
              const p = 36 + v * 356;
              return (
                <g key={v}>
                  <line x1={p} y1={24} x2={p} y2={380} stroke="rgba(255,255,255,0.08)" strokeDasharray="3 3" />
                  <line x1={36} y1={380 - v * 356} x2={392} y2={380 - v * 356} stroke="rgba(255,255,255,0.08)" strokeDasharray="3 3" />
                </g>
              );
            })}
            {/* Module coverage boxes & centers */}
            {filtered.map((m) => {
              const [t0, t1] = m.director_constraints.tension_range;
              const [v0, v1] = m.director_constraints.tempo_range;
              const x = 36 + t0 * 356;
              const w = (t1 - t0) * 356;
              const y = 380 - v1 * 356;
              const h = (v1 - v0) * 356;
              const cx = x + w / 2;
              const cy = y + h / 2;
              const col = GROUP_COLORS[m.group] || "#d2a65a";
              const isActive = activeBeat?.module.id === m.id;
              return (
                <g key={m.id}>
                  <rect
                    x={x}
                    y={y}
                    width={w}
                    height={h}
                    fill={col}
                    fillOpacity={isActive ? 0.24 : 0.045}
                    stroke={col}
                    strokeOpacity={isActive ? 0.95 : 0.25}
                    strokeWidth={isActive ? 1.8 : 0.7}
                  />
                  <circle cx={cx} cy={cy} r={isActive ? 5 : 2.8} fill={col} />
                </g>
              );
            })}

            {/* Current Beat Predicted (tension, tempo) Crosshair */}
            {activeBeat && (
              <g>
                <line
                  x1={36 + activeBeat.director.tension * 356}
                  y1={24}
                  x2={36 + activeBeat.director.tension * 356}
                  y2={380}
                  stroke="#ffffff"
                  strokeWidth="1"
                  strokeDasharray="2 2"
                />
                <line
                  x1={36}
                  y1={380 - activeBeat.director.tempo * 356}
                  x2={392}
                  y2={380 - activeBeat.director.tempo * 356}
                  stroke="#ffffff"
                  strokeWidth="1"
                  strokeDasharray="2 2"
                />
                <circle
                  cx={36 + activeBeat.director.tension * 356}
                  cy={380 - activeBeat.director.tempo * 356}
                  r={6}
                  fill="none"
                  stroke="#ffffff"
                  strokeWidth="2"
                />
              </g>
            )}

            {/* Axis Labels */}
            <text x="214" y="406" textAnchor="middle" fill="#9b9987" fontSize="11" fontFamily="JetBrains Mono">
              TENSION 张力 [0.0 → 1.0]
            </text>
            <text
              x="14"
              y="202"
              textAnchor="middle"
              fill="#9b9987"
              fontSize="11"
              fontFamily="JetBrains Mono"
              transform="rotate(-90 14 202)"
            >
              TEMPO 速率 [0.0 → 1.0]
            </text>
          </svg>

          <div className="mt-4 grid grid-cols-2 gap-1.5 text-[10px] font-mono-tech">
            {groups.map((g) => (
              <div key={g} className="flex items-center gap-2">
                <span className="inline-block h-2.5 w-2.5" style={{ backgroundColor: GROUP_COLORS[g] || "#d2a65a" }} />
                <span className="truncate text-[var(--cde-muted)]">{g}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Right 7 cols: Searchable 42-Module Table */}
      <div className="xl:col-span-7 border border-[var(--cde-border)] bg-[var(--cde-surface)] flex flex-col">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--cde-border)] bg-[var(--cde-bg)] px-4 py-3">
          <div className="flex items-center gap-2 flex-1 min-w-[200px]">
            <Search className="h-3.5 w-3.5 text-[var(--cde-muted)]" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="搜索模组 ID / 语义锚点 / 触发词..."
              className="w-full bg-transparent text-xs text-[var(--cde-text)] focus:outline-none"
            />
          </div>
          <select
            value={groupFilter}
            onChange={(e) => setGroupFilter(e.target.value)}
            className="border border-[var(--cde-border)] bg-[var(--cde-bg)] px-2 py-1 text-[11px] text-[var(--cde-text)] focus:outline-none"
          >
            <option value="ALL">全部 7 分组 ({modules.length})</option>
            {groups.map((g) => (
              <option key={g} value={g}>
                {g}
              </option>
            ))}
          </select>
        </div>

        <div className="max-h-[540px] overflow-y-auto divide-y divide-[var(--cde-border)]">
          {filtered.map((m) => {
            const isActive = activeBeat?.module.id === m.id;
            return (
              <div
                key={m.id}
                className={`p-3 text-xs ${isActive ? "bg-[var(--cde-primary)]/15" : "bg-[var(--cde-bg)]/40 hover:bg-[var(--cde-surface-hi)]"}`}
              >
                <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                  <div className="flex items-center gap-2">
                    <span
                      className="inline-block h-2.5 w-2.5"
                      style={{ backgroundColor: GROUP_COLORS[m.group] || "#d2a65a" }}
                    />
                    <span className="font-mono-tech font-bold text-[var(--cde-text)]">{m.id}</span>
                    <span className="border border-[var(--cde-border)] px-1.5 py-0.5 text-[10px] text-[var(--cde-muted)]">
                      {m.director_constraints.shot_scale}
                    </span>
                    <span className="text-[10px] text-[var(--cde-primary)]">COST {m.complexity_cost}</span>
                  </div>
                  <div className="font-mono-tech text-[10px] text-[var(--cde-muted)]">
                    T:[{m.director_constraints.tension_range.join("–")}] · V:[{m.director_constraints.tempo_range.join("–")}] · CD:{m.director_constraints.cooldown_beats}
                  </div>
                </div>
                <p className="text-[11px] text-[var(--cde-text)]/90 mb-1.5">{m.semantic_anchor}</p>
                <div className="flex flex-wrap gap-1 text-[10px] font-mono-tech">
                  {m.trigger_keywords.map((kw) => (
                    <span key={kw} className="border border-[var(--cde-border)] bg-[var(--cde-bg)] px-1.5 py-0.5 text-[var(--cde-primary)]">
                      #{kw}
                    </span>
                  ))}
                  <span className="ml-auto text-[var(--cde-muted)]">
                    HUD: {String(m.tracks.mechanism_hud?.primitive || "-")}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
