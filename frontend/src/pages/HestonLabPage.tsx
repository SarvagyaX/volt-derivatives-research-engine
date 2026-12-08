import { useEffect, useState } from 'react';
import { FlaskConical, Play, Sparkles } from 'lucide-react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { AlertBanner } from '@/components/ui/AlertBanner';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { MetricTile } from '@/components/ui/MetricTile';
import { NumberField } from '@/components/ui/NumberField';
import { Panel } from '@/components/ui/Panel';
import { SegmentedControl } from '@/components/ui/SegmentedControl';
import { formatCurrency, formatNumber, formatPct } from '@/lib/utils';
import { phase2Api } from '@/services/phase2Api';
import { phase3Api } from '@/services/phase3Api';
import type { OptionType } from '@/types/api';
import type { HestonCalibrateResponse, HestonPriceResponse } from '@/types/phase3';

export function HestonLabPage() {
  const [spot, setSpot] = useState(100);
  const [strike, setStrike] = useState(100);
  const [maturity, setMaturity] = useState(1.0);
  const [rate, setRate] = useState(0.04);
  const [divYield, setDivYield] = useState(0.01);
  const [optionType, setOptionType] = useState<OptionType>('call');

  const [v0, setV0] = useState(0.04);
  const [kappa, setKappa] = useState(2.0);
  const [theta, setTheta] = useState(0.05);
  const [xi, setXi] = useState(0.35);
  const [rho, setRho] = useState(-0.65);

  const [runMc, setRunMc] = useState(true);
  const [mcPaths, setMcPaths] = useState(15_000);
  const [mcSteps, setMcSteps] = useState(100);
  const [seed, setSeed] = useState(42);

  const [priceRes, setPriceRes] = useState<HestonPriceResponse | null>(null);
  const [calRes, setCalRes] = useState<HestonCalibrateResponse | null>(null);
  const [loadingPrice, setLoadingPrice] = useState(false);
  const [loadingCal, setLoadingCal] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const liveFellerLhs = 2 * kappa * theta;
  const liveFellerRhs = xi * xi;
  const liveFellerRatio = liveFellerRhs > 0 ? liveFellerLhs / liveFellerRhs : 0;

  const handlePrice = async () => {
    setLoadingPrice(true);
    setError(null);
    setNotice(null);
    try {
      const res = await phase3Api.priceHeston({
        spot,
        strike,
        time_to_maturity: maturity,
        rate,
        dividend_yield: divYield,
        option_type: optionType,
        params: { v0, kappa, theta, xi, rho },
        run_monte_carlo: runMc,
        mc_paths: mcPaths,
        mc_steps: mcSteps,
        seed,
      });
      setPriceRes(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Heston pricing failed.');
    } finally {
      setLoadingPrice(false);
    }
  };

  const handleCalibrateDemo = async () => {
    setLoadingCal(true);
    setError(null);
    setNotice(null);
    try {
      const res = await phase3Api.calibrateHeston({
        use_synthetic_demo: true,
        spot,
        rate,
        dividend_yield: divYield,
      });
      setCalRes(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Heston calibration failed.');
    } finally {
      setLoadingCal(false);
    }
  };

  useEffect(() => {
    void handlePrice();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSaveExperiment = async () => {
    if (!priceRes) return;
    try {
      const saved = await phase2Api.createExperiment({
        name: `Heston ${optionType.toUpperCase()} (S=${spot}, K=${strike})`,
        category: 'heston',
        model: 'Heston CF + Full-Truncation MC',
        parameters: {
          spot,
          strike,
          time_to_maturity: maturity,
          rate,
          dividend_yield: divYield,
          option_type: optionType,
          v0,
          kappa,
          theta,
          xi,
          rho,
        },
        results: {
          cf_price: priceRes.characteristic_function.price,
          bsm_equiv_price: priceRes.characteristic_function.bsm_equiv_atm_vol_price,
          mc_price: priceRes.monte_carlo?.price ?? null,
        },
        diagnostics: {
          feller_satisfied: priceRes.characteristic_function.feller_satisfied,
          feller_ratio: priceRes.characteristic_function.feller_ratio,
        },
        seed,
        runtime_ms:
          priceRes.characteristic_function.runtime_ms +
          (priceRes.monte_carlo?.runtime_ms ?? 0),
      });
      setNotice(`Saved Experiment #${saved.id}: '${saved.name}'.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save Heston experiment.');
    }
  };

  const firstMaturity = calRes?.points[0]?.maturity_years ?? null;
  const smilePoints = calRes
    ? calRes.points.filter((p) => firstMaturity !== null && p.maturity_years === firstMaturity)
    : [];

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
      <div className="space-y-4 xl:col-span-4">
        <Panel
          title="Heston Stochastic Volatility"
          subtitle="Albrecher 'Little Heston Trap' CF & Full-Truncation Euler MC"
          actions={
            <Badge variant={liveFellerRatio > 1 ? 'success' : 'warning'}>
              Feller {liveFellerRatio > 1 ? 'OK' : 'Violated'} ({liveFellerRatio.toFixed(2)}x)
            </Badge>
          }
        >
          <form
            noValidate
            onSubmit={(e) => {
              e.preventDefault();
              void handlePrice();
            }}
            className="space-y-3"
          >
            <SegmentedControl<OptionType>
              label="Option Type"
              value={optionType}
              onChange={setOptionType}
              options={[
                { value: 'call', label: 'European Call' },
                { value: 'put', label: 'European Put' },
              ]}
            />

            <div className="grid grid-cols-2 gap-2.5">
              <NumberField label="Spot (S)" unit="$" min="0.01" value={spot} onChange={(e) => setSpot(Number(e.target.value))} />
              <NumberField label="Strike (K)" unit="$" min="0.01" value={strike} onChange={(e) => setStrike(Number(e.target.value))} />
              <NumberField label="Maturity (T)" unit="yr" step="0.05" min="0.01" value={maturity} onChange={(e) => setMaturity(Number(e.target.value))} />
              <NumberField label="Rate (r)" unit="dec" step="0.005" value={rate} onChange={(e) => setRate(Number(e.target.value))} />
              <NumberField label="Div Yield (q)" unit="dec" step="0.005" value={divYield} onChange={(e) => setDivYield(Number(e.target.value))} />
              <NumberField label="Initial Var (v₀)" step="0.005" min="0.0001" value={v0} onChange={(e) => setV0(Number(e.target.value))} />
              <NumberField label="Mean Rev (κ)" step="0.1" min="0.01" value={kappa} onChange={(e) => setKappa(Number(e.target.value))} />
              <NumberField label="Long Var (θ)" step="0.005" min="0.0001" value={theta} onChange={(e) => setTheta(Number(e.target.value))} />
              <NumberField label="Vol of Var (ξ)" step="0.02" min="0.001" value={xi} onChange={(e) => setXi(Number(e.target.value))} />
              <NumberField label="Spot/Var Corr (ρ)" step="0.05" min="-0.99" max="0.99" value={rho} onChange={(e) => setRho(Number(e.target.value))} />
            </div>

            <label className="flex items-center gap-2 text-xs text-volt-text">
              <input
                type="checkbox"
                checked={runMc}
                onChange={(e) => setRunMc(e.target.checked)}
                className="accent-volt-accent"
              />
              <span>Run Antithetic Full-Truncation MC Cross-Check</span>
            </label>

            {runMc && (
              <div className="grid grid-cols-3 gap-2">
                <NumberField label="MC Paths" step="1000" min="500" max="100000" value={mcPaths} onChange={(e) => setMcPaths(Math.round(Number(e.target.value)))} />
                <NumberField label="Time Steps" step="10" min="10" max="400" value={mcSteps} onChange={(e) => setMcSteps(Math.round(Number(e.target.value)))} />
                <NumberField label="Seed" step="1" min="0" value={seed} onChange={(e) => setSeed(Math.round(Number(e.target.value)))} />
              </div>
            )}

            <Button type="submit" className="w-full" disabled={loadingPrice}>
              <Play className="h-3.5 w-3.5" />
              {loadingPrice ? 'Pricing Heston Model...' : 'Price Heston Option'}
            </Button>
          </form>
        </Panel>

        <Panel
          title="Heston Parameter Calibration"
          subtitle="Fit (v₀, κ, θ, ξ, ρ) to synthetic cross-sectional quotes"
          actions={<Badge variant="warning">Simulated Quotes</Badge>}
        >
          <Button
            type="button"
            variant="secondary"
            className="w-full"
            disabled={loadingCal}
            onClick={() => void handleCalibrateDemo()}
          >
            <Sparkles className="h-3.5 w-3.5" />
            {loadingCal ? 'Calibrating Heston...' : 'Calibrate Heston to Synthetic Chain'}
          </Button>
        </Panel>
      </div>

      <div className="space-y-4 xl:col-span-8">
        {error && <AlertBanner variant="error" title="Heston Engine Error" message={error} />}
        {notice && <AlertBanner variant="info" title="Saved" message={notice} />}

        {priceRes && (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <MetricTile
                label="Heston CF Price"
                value={formatCurrency(priceRes.characteristic_function.price, 4)}
                sublabel={`P1=${formatNumber(priceRes.characteristic_function.p1, 4)} | ${priceRes.characteristic_function.runtime_ms.toFixed(1)} ms`}
                tone="accent"
              />
              <MetricTile
                label="Full-Truncation MC"
                value={priceRes.monte_carlo ? formatCurrency(priceRes.monte_carlo.price, 4) : 'Disabled'}
                sublabel={
                  priceRes.monte_carlo
                    ? `SE ±${formatNumber(priceRes.monte_carlo.standard_error, 4)} (${priceRes.monte_carlo.runtime_ms.toFixed(0)} ms)`
                    : 'Enable MC checkbox'
                }
                tone="positive"
              />
              <MetricTile
                label="Const-Vol BSM (√v₀)"
                value={formatCurrency(priceRes.characteristic_function.bsm_equiv_atm_vol_price, 4)}
                sublabel={`Diff: ${formatNumber(priceRes.characteristic_function.price - priceRes.characteristic_function.bsm_equiv_atm_vol_price, 4)}`}
              />
              <MetricTile
                label="Feller Ratio (2κθ/ξ²)"
                value={`${formatNumber(priceRes.characteristic_function.feller_ratio, 3)}x`}
                sublabel={
                  priceRes.characteristic_function.feller_satisfied
                    ? 'Strictly > 1.0 (zero unreachable)'
                    : '≤ 1.0 (full truncation active)'
                }
                tone={priceRes.characteristic_function.feller_satisfied ? 'positive' : 'warning'}
              />
            </div>

            {priceRes.monte_carlo && priceRes.monte_carlo.convergence_series.length > 0 && (
              <Panel
                title="Heston Full-Truncation MC Convergence vs Characteristic Function"
                subtitle={`Negative variance observations clamped: ${formatPct(priceRes.monte_carlo.negative_variance_fraction, 2)} | |MC - CF| = ${formatNumber(Math.abs(priceRes.monte_carlo.pricing_error_vs_cf), 4)}`}
                actions={
                  <Button size="sm" variant="secondary" onClick={() => void handleSaveExperiment()}>
                    <FlaskConical className="h-3.5 w-3.5" /> Save Experiment
                  </Button>
                }
              >
                <div className="h-56 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart
                      data={priceRes.monte_carlo.convergence_series.map((pt) => ({
                        paths: pt.paths,
                        mc_price: Number(pt.mc_price.toFixed(5)),
                        cf_benchmark: Number(priceRes.characteristic_function.price.toFixed(5)),
                      }))}
                    >
                      <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                      <XAxis dataKey="paths" stroke="#8B95A5" tick={{ fontSize: 10 }} />
                      <YAxis domain={['auto', 'auto']} stroke="#8B95A5" tick={{ fontSize: 10 }} tickFormatter={(v: number) => `$${v.toFixed(2)}`} />
                      <Tooltip contentStyle={{ backgroundColor: '#10141B', borderColor: '#232B38', fontSize: '11px' }} />
                      <Legend wrapperStyle={{ fontSize: '11px' }} />
                      <Line type="monotone" dataKey="mc_price" name="MC Price" stroke="#38BDF8" strokeWidth={2} isAnimationActive={false} />
                      <Line type="monotone" dataKey="cf_benchmark" name="CF Benchmark" stroke="#10B981" strokeDasharray="4 4" dot={false} strokeWidth={1.8} isAnimationActive={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </Panel>
            )}

            <Panel title="Numerical Implementation Notes">
              <ul className="space-y-1 text-xs text-volt-muted">
                {priceRes.characteristic_function.notes.map((n) => (
                  <li key={n}>• {n}</li>
                ))}
              </ul>
            </Panel>
          </>
        )}

        {calRes && (
          <Panel
            title="Calibrated Heston Parameters & Implied Smile Fit"
            subtitle={`RMSE(Price): ${formatNumber(calRes.rmse_price, 5)} | RMSE(IV): ${calRes.rmse_iv != null ? formatPct(calRes.rmse_iv, 2) : '—'} | Runtime: ${calRes.runtime_ms.toFixed(1)} ms`}
            actions={
              <Badge variant={calRes.converged ? 'success' : 'warning'}>
                {calRes.converged ? 'Converged' : 'Optimizer Stopped'}
              </Badge>
            }
          >
            {calRes.is_synthetic && (
              <AlertBanner
                variant="warning"
                title="CALIBRATED ON SYNTHETIC DEMO QUOTES"
                message="These option prices were generated synthetically for parameter recovery demonstration."
                className="mb-3"
              />
            )}
            <div className="mb-3 grid grid-cols-5 gap-2 text-center font-mono text-[11px]">
              <div className="rounded border border-volt-border bg-volt-bg p-1.5">v₀={formatNumber(calRes.params.v0, 4)}</div>
              <div className="rounded border border-volt-border bg-volt-bg p-1.5">κ={formatNumber(calRes.params.kappa, 3)}</div>
              <div className="rounded border border-volt-border bg-volt-bg p-1.5">θ={formatNumber(calRes.params.theta, 4)}</div>
              <div className="rounded border border-volt-border bg-volt-bg p-1.5">ξ={formatNumber(calRes.params.xi, 3)}</div>
              <div className="rounded border border-volt-border bg-volt-bg p-1.5">ρ={formatNumber(calRes.params.rho, 3)}</div>
            </div>

            {smilePoints.length > 0 && (
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart
                    data={smilePoints.map((p) => ({
                      strike: p.strike,
                      market_iv: p.market_iv != null ? Number((p.market_iv * 100).toFixed(2)) : null,
                      model_iv: p.model_iv != null ? Number((p.model_iv * 100).toFixed(2)) : null,
                    }))}
                  >
                    <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                    <XAxis dataKey="strike" stroke="#8B95A5" tick={{ fontSize: 10 }} />
                    <YAxis stroke="#8B95A5" tick={{ fontSize: 10 }} tickFormatter={(v: number) => `${v.toFixed(1)}%`} />
                    <Tooltip contentStyle={{ backgroundColor: '#10141B', borderColor: '#232B38', fontSize: '11px' }} />
                    <Legend wrapperStyle={{ fontSize: '11px' }} />
                    <Line type="monotone" dataKey="market_iv" name="Market IV (%)" stroke="#38BDF8" strokeWidth={2} isAnimationActive={false} />
                    <Line type="monotone" dataKey="model_iv" name="Heston Model IV (%)" stroke="#F59E0B" strokeDasharray="4 4" strokeWidth={2} isAnimationActive={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </Panel>
        )}
      </div>
    </div>
  );
}
