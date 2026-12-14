import React from "react";
import { Activity, AlertTriangle, CheckCircle2, Cpu } from "lucide-react";
import type { DirectResponse, TimelineBeat } from "../types";

interface TimelineSequencerProps {
  result: DirectResponse | null;
  currentTime: number;
  selectedBeatIdx: number;
  onSelectBeat: (beat: TimelineBeat) => void;
}

const GROUP_SHORT: Record<string, string> = {
  HIGH_IMPACT_STRIKE: "IMPACT",
  SUSPENSE_HOLD: "SUSPENSE",
  DISCOVERY_REVEAL: "REVEAL",
  CONTINUOUS_FLOW: "FLOW",
  TECHNICAL_EXPLAIN: "TECH",
  LIVELY_PULSE: "PULSE",
  WIDE_BREATHER: "BREATHER",
};

export const TimelineSequencer: React.FC<TimelineSequencerProps> = ({
  result,
  currentTime,
  selectedBeatIdx,
  onSelectBeat,
}) => {
  if (!result || result.timeline.length === 0) {
    return (
      <div className="border border-[var(--cde-border)] bg-[var(--cde-surface)] p-6 text-xs text-[var(--cde-muted)]">
        [ TIMELINE_IDLE ] 输入文本并点击「编译导演时间轴」，ONNX INT8 引擎将在 &lt;20ms 内输出完整节拍规划。
      </div>
    );
  }

  const beats = result.timeline;
  const selected = beats[selectedBeatIdx] || beats[0];
  const svgW = 800;
  const svgH = 96;

  const predPoints = beats
    .map((b, i) => {
      const x = beats.length === 1 ? svgW / 2 : (i / (beats.length - 1)) * (svgW - 40) + 20;
      const y = svgH - 12 - b.director.tension * (svgH - 24);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  const curvePoints = beats
    .map((b, i) => {
      const x = beats.length === 1 ? svgW / 2 : (i / (beats.length - 1)) * (svgW - 40) + 20;
      const y = svgH - 12 - b.target_curve_tension * (svgH - 24);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  return (
    <div className="flex flex-col border border-[var(--cde-border)] bg-[var(--cde-surface)]">
      {/* Telemetry KPI Strip */}
      <div className="grid grid-cols-2 md:grid-cols-6 gap-px bg-[var(--cde-border)] border-b border-[var(--cde-border)] text-[11px]">
        <div className="bg-[var(--cde-bg)] px-3 py-2">
          <div className="text-[var(--cde-muted)] uppercase">ONNX 推理耗时</div>
          <div className="font-mono-tech text-sm font-bold text-[var(--cde-primary)] flex items-center gap-1.5">
            <Cpu className="h-3.5 w-3.5" />
            {result.inference_ms.toFixed(2)} ms
            <span className="text-[10px] font-normal text-[var(--cde-muted)]">({result.per_beat_ms.toFixed(2)}ms/拍)</span>
          </div>
        </div>
        <div className="bg-[var(--cde-bg)] px-3 py-2">
          <div className="text-[var(--cde-muted)] uppercase">非法状态转移</div>
          <div className="font-mono-tech text-sm font-bold flex items-center gap-1.5">
            {result.telemetry.illegal_transitions === 0 ? (
              <CheckCircle2 className="h-3.5 w-3.5 text-[#86d9ca]" />
            ) : (
              <AlertTriangle className="h-3.5 w-3.5 text-[#ff6755]" />
            )}
            {result.telemetry.illegal_transitions}
          </div>
        </div>
        <div className="bg-[var(--cde-bg)] px-3 py-2">
          <div className="text-[var(--cde-muted)] uppercase">密度预算超限</div>
          <div className="font-mono-tech text-sm font-bold">
            {result.telemetry.budget_violations}{" "}
            <span className="text-[10px] font-normal text-[var(--cde-muted)]">(MAX {result.telemetry.max_pair_complexity})</span>
          </div>
        </div>
        <div className="bg-[var(--cde-bg)] px-3 py-2">
          <div className="text-[var(--cde-muted)] uppercase">3拍重复率</div>
          <div className="font-mono-tech text-sm font-bold">
            {(result.telemetry.recent3_repeat_rate * 100).toFixed(1)}%
          </div>
        </div>
        <div className="bg-[var(--cde-bg)] px-3 py-2">
          <div className="text-[var(--cde-muted)] uppercase">启用唯一模组</div>
          <div className="font-mono-tech text-sm font-bold">
            {result.telemetry.unique_modules} / {result.beat_count}
          </div>
        </div>
        <div className="bg-[var(--cde-bg)] px-3 py-2">
          <div className="text-[var(--cde-muted)] uppercase">包络拟合 MAE</div>
          <div className="font-mono-tech text-sm font-bold flex items-center gap-1">
            <Activity className="h-3.5 w-3.5 text-[var(--cde-primary)]" />
            {result.telemetry.curve_fit_mae.toFixed(3)}
          </div>
        </div>
      </div>

      {/* Macro Tension Envelope vs Predicted Tension SVG Plot */}
      <div className="border-b border-[var(--cde-border)] bg-[var(--cde-bg)]/80 px-3 py-2">
        <div className="flex items-center justify-between text-[10px] uppercase text-[var(--cde-muted)] mb-1">
          <span>[ TENSION ENVELOPE // 实测张力(实线) vs 宏观导演包络(虚线) ]</span>
          <span>CURVE: {result.curve_preset.toUpperCase()}</span>
        </div>
        <svg viewBox={`0 0 ${svgW} ${svgH}`} className="w-full h-20 block">
          <line x1="20" y1={svgH / 2} x2={svgW - 20} y2={svgH / 2} stroke="rgba(255,255,255,0.08)" strokeDasharray="3 3" />
          <polyline fill="none" stroke="var(--cde-secondary)" strokeWidth="1.5" strokeDasharray="5 4" points={curvePoints} />
          <polyline fill="none" stroke="var(--cde-primary)" strokeWidth="2.2" points={predPoints} />
          {beats.map((b, i) => {
            const x = beats.length === 1 ? svgW / 2 : (i / (beats.length - 1)) * (svgW - 40) + 20;
            const y = svgH - 12 - b.director.tension * (svgH - 24);
            const active = i === selectedBeatIdx;
            return (
              <g key={b.index} onClick={() => onSelectBeat(b)} className="cursor-pointer">
                <circle
                  cx={x}
                  cy={y}
                  r={active ? 6 : 4}
                  fill={b.director.tension >= 0.7 ? "#ff6755" : "var(--cde-primary)"}
                  stroke="var(--cde-bg)"
                  strokeWidth="1.5"
                />
              </g>
            );
          })}
        </svg>
      </div>

      {/* Horizontal Beat Blocks */}
      <div className="flex overflow-x-auto divide-x divide-[var(--cde-border)] border-b border-[var(--cde-border)]">
        {beats.map((b) => {
          const isCurrent = currentTime >= b.start_s && currentTime < b.end_s;
          const isSelected = b.index === selectedBeatIdx;
          return (
            <button
              key={b.index}
              type="button"
              onClick={() => onSelectBeat(b)}
              style={{ minWidth: `${Math.max(175, Math.round(b.duration_s * 54))}px` }}
              className={`flex flex-col text-left p-2.5 transition-colors cursor-pointer ${
                isSelected
                  ? "bg-[var(--cde-primary)]/18 outline outline-1 -outline-offset-1 outline-[var(--cde-primary)]"
                  : isCurrent
                    ? "bg-[var(--cde-surface-hi)]"
                    : "bg-[var(--cde-surface)] hover:bg-[var(--cde-surface-hi)]"
              }`}
            >
              <div className="flex items-center justify-between text-[10px] font-mono-tech mb-1">
                <span className="font-bold text-[var(--cde-primary)]">
                  B{String(b.index + 1).padStart(2, "0")} · {b.duration_s.toFixed(1)}s
                </span>
                <span className="border border-[var(--cde-border)] px-1 text-[9px] text-[var(--cde-muted)]">
                  {GROUP_SHORT[b.module.group] || b.module.group} · C{b.module.complexity_cost}
                </span>
              </div>
              <div className="text-[11px] font-bold text-[var(--cde-text)] truncate mb-1">
                {b.module.id.replace("MOD_", "")}
              </div>
              <div className="text-[11px] text-[var(--cde-muted)] line-clamp-2 leading-snug mb-2">
                {b.text}
              </div>
              <div className="mt-auto grid grid-cols-2 gap-1 text-[10px] font-mono-tech">
                <div>
                  <span className="text-[var(--cde-muted)]">T </span>
                  <span className={b.director.tension >= 0.7 ? "text-[#ff6755] font-bold" : "text-[var(--cde-text)]"}>
                    {b.director.tension.toFixed(2)}
                  </span>
                </div>
                <div>
                  <span className="text-[var(--cde-muted)]">V </span>
                  <span>{b.director.tempo.toFixed(2)}</span>
                </div>
              </div>
            </button>
          );
        })}
      </div>

      {/* Selected Beat Utility AI Audit Inspector */}
      {selected && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-px bg-[var(--cde-border)] text-xs">
          <div className="bg-[var(--cde-bg)] p-3">
            <div className="text-[10px] uppercase text-[var(--cde-primary)] mb-1.5">
              [ 4D 神经输出 // BEAT_{String(selected.index + 1).padStart(2, "0")} ]
            </div>
            <div className="space-y-1.5 font-mono-tech text-[11px]">
              <div className="flex justify-between">
                <span className="text-[var(--cde-muted)]">TENSION 张力</span>
                <span className="font-bold">{selected.director.tension.toFixed(4)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--cde-muted)]">TEMPO 速率</span>
                <span className="font-bold">{selected.director.tempo.toFixed(4)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--cde-muted)]">SHOT_SCALE 景别</span>
                <span>
                  {selected.director.shot_scale} ({Math.round(selected.director.shot_scale_conf * 100)}%)
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--cde-muted)]">MOOD 色温</span>
                <span>
                  {selected.director.mood} ({Math.round(selected.director.mood_conf * 100)}%)
                </span>
              </div>
            </div>
          </div>

          <div className="bg-[var(--cde-bg)] p-3">
            <div className="text-[10px] uppercase text-[var(--cde-primary)] mb-1.5">
              [ 效用评分拆解 // SCORE = {selected.utility_score.toFixed(3)} ]
            </div>
            <div className="grid grid-cols-2 gap-x-4 gap-y-1 font-mono-tech text-[11px]">
              <div className="flex justify-between">
                <span className="text-[var(--cde-muted)]">Sim(f16)</span>
                <span>{selected.score_breakdown.sim.toFixed(3)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--cde-muted)]">P_trans</span>
                <span>{selected.score_breakdown.p_trans.toFixed(3)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--cde-muted)]">Director</span>
                <span>{selected.score_breakdown.director_match.toFixed(3)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--cde-muted)]">Curve</span>
                <span>{selected.score_breakdown.curve_match.toFixed(3)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--cde-muted)]">Lexicon</span>
                <span>+{selected.score_breakdown.lexicon.toFixed(3)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--cde-muted)]">Fatigue</span>
                <span className="text-[#ff6755]">-{selected.score_breakdown.fatigue.toFixed(3)}</span>
              </div>
            </div>
          </div>

          <div className="bg-[var(--cde-bg)] p-3">
            <div className="text-[10px] uppercase text-[var(--cde-primary)] mb-1.5">
              [ TOP-3 候选模组 & 动态参数绑定 ]
            </div>
            <div className="space-y-1 font-mono-tech text-[11px]">
              {selected.top3_candidates.map((c, idx) => (
                <div key={c.module_id} className="flex justify-between">
                  <span className={idx === 0 ? "text-[var(--cde-primary)] font-bold" : "text-[var(--cde-muted)]"}>
                    #{idx + 1} {c.module_id.replace("MOD_", "")}
                  </span>
                  <span>
                    {c.score.toFixed(3)} (cos {c.sim.toFixed(2)})
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
