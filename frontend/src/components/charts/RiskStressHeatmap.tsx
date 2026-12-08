import { formatCurrency } from '@/lib/utils';

interface RiskStressHeatmapProps {
  spotPcts: number[];
  volPts: number[];
  matrix: number[][];
}

export function RiskStressHeatmap({
  spotPcts,
  volPts,
  matrix,
}: RiskStressHeatmapProps) {
  const flat = matrix.flat();
  const maxAbs = Math.max(1e-6, ...flat.map((v) => Math.abs(v)));

  const cellStyle = (val: number) => {
    const ratio = Math.min(Math.abs(val) / maxAbs, 1);
    const alpha = (0.12 + ratio * 0.48).toFixed(2);
    if (val > 1e-6) {
      return { backgroundColor: `rgba(16, 185, 129, ${alpha})` };
    }
    if (val < -1e-6) {
      return { backgroundColor: `rgba(244, 63, 94, ${alpha})` };
    }
    return { backgroundColor: 'rgba(30, 41, 59, 0.35)' };
  };

  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-center font-mono text-[11px] tabular-nums">
        <thead>
          <tr>
            <th className="border border-volt-border bg-volt-bg px-2 py-1.5 text-left text-[10px] uppercase text-volt-muted">
              Vol \ Spot
            </th>
            {spotPcts.map((sp) => (
              <th
                key={sp}
                className="border border-volt-border bg-volt-bg px-2 py-1.5 text-[10px] text-volt-muted"
              >
                {sp > 0 ? `+${sp}%` : `${sp}%`}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {volPts.map((vp, rIdx) => (
            <tr key={vp}>
              <th className="border border-volt-border bg-volt-bg px-2 py-1.5 text-left text-[10px] text-volt-muted">
                {vp > 0 ? `+${vp}pt` : `${vp}pt`}
              </th>
              {(matrix[rIdx] ?? []).map((val, cIdx) => (
                <td
                  key={`${rIdx}-${cIdx}`}
                  style={cellStyle(val)}
                  className="border border-volt-border/70 px-2 py-1.5 text-volt-text"
                  title={`Spot ${spotPcts[cIdx]}%, Vol ${vp}pt -> P/L ${formatCurrency(val)}`}
                >
                  {formatCurrency(val, 0)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
