import { useEffect, useRef } from 'react';
import Plotly from 'plotly.js-gl3d-dist-min';

interface PlotlySurfaceChartProps {
  strikes: number[];
  maturities: number[];
  ivGrid: number[][];
}

export function PlotlySurfaceChart({
  strikes,
  maturities,
  ivGrid,
}: PlotlySurfaceChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || strikes.length === 0 || maturities.length === 0) return;

    const zPct = ivGrid.map((row) => row.map((v) => Number((v * 100).toFixed(2))));

    void Plotly.react(
      el,
      [
        {
          type: 'surface',
          x: strikes,
          y: maturities,
          z: zPct,
          colorscale: [
            [0, '#0F172A'],
            [0.35, '#0284C7'],
            [0.7, '#38BDF8'],
            [1, '#F59E0B'],
          ],
          colorbar: {
            title: { text: 'IV (%)', font: { color: '#E6ECF5', size: 11 } },
            tickfont: { color: '#8B95A5', size: 10 },
          },
          hovertemplate:
            'Strike: $%{x:.2f}<br>Maturity: %{y:.3f}y<br>IV: %{z:.2f}%<extra></extra>',
        },
      ],
      {
        paper_bgcolor: '#10141B',
        plot_bgcolor: '#10141B',
        margin: { l: 0, r: 0, t: 10, b: 0 },
        scene: {
          bgcolor: '#090B0E',
          xaxis: {
            title: { text: 'Strike ($)', font: { color: '#8B95A5', size: 11 } },
            tickfont: { color: '#8B95A5', size: 10 },
            gridcolor: '#232B38',
          },
          yaxis: {
            title: { text: 'Maturity (yr)', font: { color: '#8B95A5', size: 11 } },
            tickfont: { color: '#8B95A5', size: 10 },
            gridcolor: '#232B38',
          },
          zaxis: {
            title: { text: 'Implied Vol (%)', font: { color: '#8B95A5', size: 11 } },
            tickfont: { color: '#8B95A5', size: 10 },
            gridcolor: '#232B38',
          },
          camera: { eye: { x: 1.55, y: -1.55, z: 0.95 } },
        },
      },
      { responsive: true, displayModeBar: true, displaylogo: false },
    );

    return () => {
      Plotly.purge(el);
    };
  }, [strikes, maturities, ivGrid]);

  return (
    <div
      ref={containerRef}
      data-testid="plotly-iv-surface"
      className="h-[380px] w-full rounded border border-volt-border/70 bg-volt-bg"
    />
  );
}
