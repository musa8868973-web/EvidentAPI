import { useState } from "react";

interface MiniSparklineProps {
  values: number[];
  stroke: string;
}

export function MiniSparkline({ values, stroke }: MiniSparklineProps) {
  if (values.length < 2) return null;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min || 1;
  const w = 68;
  const h = 28;
  const pts = values.map((v, i) => {
    const x = (i / (values.length - 1)) * w;
    const y = h - 4 - ((v - min) / span) * (h - 8);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  });

  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} className="overflow-visible">
      <polyline
        fill="none"
        stroke={stroke}
        strokeWidth={1.8}
        strokeLinecap="round"
        strokeLinejoin="round"
        points={pts.join(" ")}
      />
    </svg>
  );
}

interface PerformancePoint {
  label: string;
  value: number;
}

export function PerformanceAreaChart({ points }: { points: PerformancePoint[] }) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(
    points.length > 2 ? points.length - 2 : null,
  );

  if (points.length === 0) {
    return (
      <div className="flex h-56 items-center justify-center text-sm text-ink-muted">
        No check telemetry recorded yet for this period.
      </div>
    );
  }

  const width = 680;
  const height = 210;
  const padL = 48;
  const padR = 16;
  const padT = 18;
  const padB = 28;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const minVal = 98.5;
  const maxVal = 100.0;
  const coords = points.map((p, idx) => {
    const x = padL + (points.length === 1 ? plotW / 2 : (idx / (points.length - 1)) * plotW);
    const clamped = Math.max(minVal, Math.min(maxVal, p.value));
    const y = padT + (1 - (clamped - minVal) / (maxVal - minVal)) * plotH;
    return { x, y, ...p };
  });

  const linePath = coords
    .map((c, idx) => `${idx === 0 ? "M" : "L"} ${c.x.toFixed(1)} ${c.y.toFixed(1)}`)
    .join(" ");
  const areaPath = `${linePath} L ${coords[coords.length - 1].x.toFixed(1)} ${(padT + plotH).toFixed(1)} L ${coords[0].x.toFixed(1)} ${(padT + plotH).toFixed(1)} Z`;

  const yTicks = [100, 99.5, 99, 98.5];
  const active = hoverIdx !== null && coords[hoverIdx] ? coords[hoverIdx] : null;

  return (
    <div className="relative w-full">
      <svg viewBox={`0 0 ${width} ${height}`} className="h-56 w-full select-none">
        <defs>
          <linearGradient id="evidentTealArea" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#1d6f72" stopOpacity="0.24" />
            <stop offset="100%" stopColor="#1d6f72" stopOpacity="0.01" />
          </linearGradient>
        </defs>

        {yTicks.map((tick) => {
          const y = padT + (1 - (tick - minVal) / (maxVal - minVal)) * plotH;
          return (
            <g key={tick}>
              <line
                x1={padL}
                y1={y}
                x2={width - padR}
                y2={y}
                stroke="#e2e8ea"
                strokeDasharray={tick === 99.5 ? "4 4" : undefined}
                strokeWidth={1}
              />
              <text
                x={padL - 8}
                y={y + 4}
                textAnchor="end"
                className="fill-ink-muted font-mono text-[10px]"
              >
                {tick}%
              </text>
            </g>
          );
        })}

        <path d={areaPath} fill="url(#evidentTealArea)" />
        <path d={linePath} fill="none" stroke="#1d6f72" strokeWidth={2.2} strokeLinejoin="round" />

        {coords.map((c, idx) => (
          <g key={`${c.label}-${idx}`}>
            {idx % Math.max(1, Math.floor(coords.length / 6)) === 0 || idx === coords.length - 1 ? (
              <text
                x={c.x}
                y={height - 6}
                textAnchor="middle"
                className="fill-ink-muted font-mono text-[10px]"
              >
                {c.label}
              </text>
            ) : null}
            <circle
              cx={c.x}
              cy={c.y}
              r={12}
              fill="transparent"
              className="cursor-pointer"
              onMouseEnter={() => setHoverIdx(idx)}
            />
          </g>
        ))}

        {active ? (
          <g>
            <circle cx={active.x} cy={active.y} r={4.5} fill="#1d6f72" stroke="#fcfdfd" strokeWidth={2} />
            <g transform={`translate(${Math.min(width - 125, Math.max(padL, active.x - 52))}, ${Math.max(4, active.y - 44)})`}>
              <rect
                width={106}
                height={36}
                rx={8}
                fill="#fcfdfd"
                stroke="#e2e8ea"
                strokeWidth={1}
              />
              <circle cx={14} cy={14} r={3.5} fill="#1b7a6e" />
              <text x={24} y={17} className="fill-ink font-mono text-[11px] font-semibold">
                {active.value.toFixed(2)}%
              </text>
              <text x={24} y={29} className="fill-ink-muted font-mono text-[9px]">
                {active.label}
              </text>
            </g>
          </g>
        ) : null}
      </svg>
    </div>
  );
}

export function UptimeBarChart({ bars }: { bars: number[] }) {
  if (bars.length === 0) {
    return (
      <div className="flex h-20 items-center justify-center text-xs text-ink-muted">
        No trend data yet.
      </div>
    );
  }
  return (
    <div className="flex h-20 items-end gap-1 pt-2">
      {bars.map((val, idx) => {
        const clamped = Math.max(12, Math.min(100, val));
        const isHigh = clamped >= 85;
        return (
          <div
            key={idx}
            title={`Day ${idx + 1}: ${clamped}%`}
            className={`flex-1 rounded-t-sm transition-all duration-200 hover:bg-teal ${
              isHigh ? "bg-teal/85" : "bg-ink-muted/45"
            }`}
            style={{ height: `${clamped}%` }}
          />
        );
      })}
    </div>
  );
}
