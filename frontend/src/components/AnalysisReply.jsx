import React, { useMemo, useState } from 'react';
import {
  Activity,
  CheckCircle2,
  Download,
  FileJson,
  FileText,
  HelpCircle,
  Info,
  Layers,
  Lock,
  Radio,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Tag,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { downloadJsonReport, downloadMarkdownReport } from '../utils/api';

const LSB_TABS = [
  { id: 'bit0_rgb', label: 'Bit 0 (RGB)' },
  { id: 'bit0_r', label: 'R LSB' },
  { id: 'bit0_g', label: 'G LSB' },
  { id: 'bit0_b', label: 'B LSB' },
  { id: 'bit1_rgb', label: 'Bit 1 (RGB)' },
  { id: 'bit2_rgb', label: 'Bit 2 (RGB)' },
];

function MetricCard({ label, value, sub, tone = 'default' }) {
  const tones = {
    default: 'border-slate-200/80 bg-white/80 dark:border-slate-800 dark:bg-slate-900/70',
    emerald: 'border-emerald-200/80 bg-emerald-50/70 dark:border-emerald-500/30 dark:bg-emerald-950/25',
    indigo: 'border-indigo-200/80 bg-indigo-50/70 dark:border-indigo-500/30 dark:bg-indigo-950/25',
    amber: 'border-amber-200/80 bg-amber-50/70 dark:border-amber-500/30 dark:bg-amber-950/25',
  };
  return (
    <div className={`rounded-2xl border p-3.5 ${tones[tone] || tones.default}`}>
      <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
        {label}
      </div>
      <div className="mt-1 font-mono text-xl font-bold text-slate-900 dark:text-white">{value}</div>
      {sub && <div className="mt-1 text-[11px] leading-snug text-slate-500 dark:text-slate-400">{sub}</div>}
    </div>
  );
}

export function AnalysisReply({ result }) {
  const s1 = result.stage1_detection || {};
  const s2 = result.stage2_decoding || {};
  const s3 = result.stage3_fallback || {};
  const img = result.image || {};

  const [activeTab, setActiveTab] = useState(
    s3.executed ? 'decoders' : 'metadata'
  );
  const [lsbPlane, setLsbPlane] = useState('bit0_rgb');
  const [mdLoading, setMdLoading] = useState(false);

  const verdictStyle = useMemo(() => {
    if (s1.verdict_code === 'watermarked') {
      return {
        wrap: 'border-emerald-300/80 bg-gradient-to-br from-emerald-50 via-teal-50/70 to-white dark:border-emerald-500/40 dark:from-emerald-950/45 dark:via-teal-950/25 dark:to-slate-900/80',
        pill: 'bg-emerald-500 text-white shadow-emerald-500/30',
        icon: CheckCircle2,
      };
    }
    if (s1.verdict_code === 'uncertain') {
      return {
        wrap: 'border-amber-300/80 bg-gradient-to-br from-amber-50 via-orange-50/60 to-white dark:border-amber-500/40 dark:from-amber-950/40 dark:via-orange-950/20 dark:to-slate-900/80',
        pill: 'bg-amber-500 text-white shadow-amber-500/30',
        icon: HelpCircle,
      };
    }
    return {
      wrap: 'border-indigo-200/90 bg-gradient-to-br from-indigo-50/90 via-sky-50/60 to-white dark:border-indigo-500/35 dark:from-indigo-950/40 dark:via-slate-900/80 dark:to-slate-900/80',
      pill: 'bg-gradient-to-r from-indigo-500 to-violet-500 text-white shadow-indigo-500/25',
      icon: ShieldAlert,
    };
  }, [s1.verdict_code]);

  const VerdictIcon = verdictStyle.icon;

  const stressChartData = useMemo(() => {
    const conds = s3.stress_tests?.conditions || [];
    return conds.map((c) => {
      const decs = Object.values(c.decoders || {});
      const bestStab = decs.reduce((acc, d) => {
        if (typeof d.bit_stability_vs_original === 'number') {
          return Math.max(acc, d.bit_stability_vs_original);
        }
        return d.detected ? Math.max(acc, 1) : acc;
      }, 0);
      return {
        label: c.label,
        asi: c.asi_lpips ?? c.rmse,
        stabilityPct: Math.round(bestStab * 100),
      };
    });
  }, [s3.stress_tests]);

  const handleMdDownload = async () => {
    setMdLoading(true);
    try {
      await downloadMarkdownReport(result);
    } finally {
      setMdLoading(false);
    }
  };

  const tabs = [
    { id: 'decoders', label: 'Public Decoders', icon: Radio, show: true },
    { id: 'metadata', label: 'Metadata & C2PA', icon: Tag, show: true },
    { id: 'lsb', label: 'LSB Planes', icon: Layers, show: Boolean(s3.lsb) },
    { id: 'fft', label: 'FFT Spectrum', icon: Activity, show: Boolean(s3.fft) },
    { id: 'stress', label: 'Stress Tests', icon: Sparkles, show: Boolean(s3.stress_tests) },
  ].filter((t) => t.show);

  return (
    <div className="animate-fade-slide space-y-4">
      {/* Stage 1 Verdict Hero */}
      <div className={`rounded-3xl border p-5 shadow-sm sm:p-6 ${verdictStyle.wrap}`}>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              <span>Stage 1 · SealBench Detection</span>
              <span>·</span>
              <span>{result.processing_time_ms} ms</span>
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-2.5">
              <span className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-sm font-bold shadow-md ${verdictStyle.pill}`}>
                <VerdictIcon className="h-4 w-4" />
                {s1.verdict}
              </span>
              {result.privacy?.uploaded_image_deleted && (
                <span className="inline-flex items-center gap-1 rounded-full bg-white/80 px-2.5 py-1 text-[11px] font-semibold text-slate-600 ring-1 ring-slate-200/80 dark:bg-slate-800/80 dark:text-slate-300 dark:ring-slate-700">
                  <Lock className="h-3 w-3 text-emerald-500" />
                  Image deleted after scan
                </span>
              )}
            </div>
          </div>

          {/* Export buttons */}
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => downloadJsonReport(result)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white/90 px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800/90 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <FileJson className="h-3.5 w-3.5 text-indigo-500" />
              JSON
            </button>
            <button
              type="button"
              onClick={handleMdDownload}
              disabled={mdLoading}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white/90 px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800/90 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              <FileText className="h-3.5 w-3.5 text-teal-500" />
              {mdLoading ? 'Building…' : 'Report'}
            </button>
          </div>
        </div>

        <ul className="mt-4 space-y-1.5 text-sm text-slate-700 dark:text-slate-200">
          {(s1.reasons || []).map((reason, i) => (
            <li key={i} className="flex items-start gap-2">
              <span className="mt-2 h-1.5 w-1.5 shrink-0 rounded-full bg-indigo-500" />
              <span>{reason}</span>
            </li>
          ))}
        </ul>

        <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-slate-200/70 pt-3 text-[11px] text-slate-500 dark:border-slate-700/60 dark:text-slate-400">
          <span>
            Image: <strong>{img.width}×{img.height}</strong> {img.format} ({((img.size_bytes || 0) / 1024).toFixed(1)} KB)
          </span>
          <span>
            Target FPR: <strong>{((s1.calibration_info?.target_fpr ?? 0.01) * 100).toFixed(0)}%</strong> · Paper τ range:{' '}
            <strong>[{s1.calibration_info?.paper_threshold_range?.join('–') || '0.57–0.65'}]</strong>
          </span>
          <span>
            Active SealBench methods: <strong>{s1.connected_sealbench_count}/{s1.total_sealbench_methods}</strong>
          </span>
        </div>
      </div>

      {/* Stage 2 — Decoding & SealBench Metrics */}
      {s2.performed ? (
        <div className="rounded-3xl border border-emerald-200/80 bg-white/90 p-5 shadow-sm dark:border-emerald-500/30 dark:bg-slate-900/80">
          <div className="mb-3 flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-emerald-600 dark:text-emerald-400">
            <ShieldCheck className="h-4 w-4" />
            Stage 2 · Decoded Message &amp; Metrics ({s2.decoder_name})
          </div>

          <div className="rounded-2xl bg-slate-900 px-4 py-3 font-mono text-sm font-semibold text-emerald-300 shadow-inner dark:bg-slate-950">
            {s2.decoded_message || '(empty payload)'}
          </div>

          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <MetricCard
              label="Confidence"
              value={s2.confidence != null ? `${(s2.confidence * 100).toFixed(1)}%` : 'BCH Verified'}
              sub={s2.confidence_note}
              tone="emerald"
            />
            <MetricCard
              label="ASI (LPIPS)"
              value={s2.asi?.available && s2.asi.asi_lpips != null ? s2.asi.asi_lpips.toFixed(4) : 'N/A'}
              sub={s2.asi?.available ? `1-SSIM ${s2.asi.one_minus_ssim} · RMSE ${s2.asi.rmse}` : 'Needs unattacked reference'}
              tone="indigo"
            />
            <MetricCard
              label="QSR"
              value={s2.qsr?.available ? `${(s2.qsr.score * 100).toFixed(0)}%` : 'N/A'}
              sub={s2.qsr?.available ? `${s2.qsr.correct}/${s2.qsr.total} (${s2.qsr.mode})` : 'Needs stored QA metadata'}
              tone={s2.qsr?.available ? 'emerald' : 'default'}
            />
            <MetricCard
              label="Bit Accuracy"
              value={s2.bit_accuracy != null ? `${(s2.bit_accuracy * 100).toFixed(1)}%` : 'N/A'}
              sub={s2.bit_accuracy_note}
              tone={s2.bit_accuracy != null ? 'indigo' : 'default'}
            />
          </div>

          {/* Bit-level reliability visual grid */}
          {s2.bit_reliability_grid?.length > 0 && (
            <div className="mt-4">
              <div className="mb-1.5 flex items-center justify-between text-[11px] font-semibold text-slate-500 dark:text-slate-400">
                <span>Extracted bit stream ({s2.bit_count} bits shown up to 256)</span>
                <span className="font-mono">1 = teal · 0 = slate</span>
              </div>
              <div className="flex flex-wrap gap-1 rounded-2xl border border-slate-200/80 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950/60">
                {s2.bit_reliability_grid.map((cell) => (
                  <span
                    key={cell.index}
                    title={`Bit #${cell.index}: ${cell.bit} (${cell.status})`}
                    className={`h-3.5 w-3.5 rounded-[4px] text-[8px] font-mono font-bold flex items-center justify-center ${
                      cell.bit
                        ? 'bg-teal-500 text-white'
                        : 'bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-400'
                    }`}
                  >
                    {cell.bit}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      ) : (
        s2.candidate_clue && (
          <div className="rounded-2xl border border-amber-300/80 bg-amber-50/70 p-4 text-xs text-amber-900 dark:border-amber-500/30 dark:bg-amber-950/30 dark:text-amber-200">
            <div className="font-bold">Unverified Clue (NOT decoded content) — {s2.candidate_clue.decoder_name}</div>
            <div className="mt-1 font-mono">{s2.candidate_clue.text_clue}</div>
            <div className="mt-1 opacity-85">{s2.candidate_clue.notes}</div>
          </div>
        )
      )}

      {/* Stage 3 Fallback Forensics & Tabs */}
      <div className="overflow-hidden rounded-3xl border border-slate-200/80 bg-white/90 shadow-sm dark:border-slate-800 dark:bg-slate-900/80">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200/80 px-4 py-3 dark:border-slate-800">
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            <Info className="h-3.5 w-3.5 text-indigo-500" />
            Stage 3 · Further Analysis &amp; Clues
          </div>
          <div className="flex flex-wrap gap-1" role="tablist" aria-label="Forensic analysis views">
            {tabs.map((t) => {
              const Icon = t.icon;
              const active = activeTab === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => setActiveTab(t.id)}
                  className={`inline-flex items-center gap-1.5 rounded-xl px-2.5 py-1.5 text-xs font-semibold transition ${
                    active
                      ? 'bg-indigo-500 text-white shadow-sm shadow-indigo-500/30'
                      : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {t.label}
                </button>
              );
            })}
          </div>
        </div>

        <div className="p-4 sm:p-5">
          {/* Tab: Public Decoders */}
          {activeTab === 'decoders' && (
            <div className="space-y-3">
              {(s3.public_decoders || []).map((d) => (
                <div
                  key={d.decoder_id}
                  className="rounded-2xl border border-slate-200/80 bg-slate-50/70 p-3.5 dark:border-slate-800 dark:bg-slate-950/40"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="text-sm font-bold text-slate-800 dark:text-slate-100">{d.name}</span>
                      <span className="ml-2 text-[11px] text-slate-500 dark:text-slate-400">{d.family}</span>
                    </div>
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wide ${
                        d.status === 'decoded'
                          ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400'
                          : d.status === 'clue_only'
                            ? 'bg-amber-500/15 text-amber-600 dark:text-amber-300'
                            : d.available
                              ? 'bg-slate-200/80 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
                              : 'bg-rose-500/10 text-rose-600 dark:text-rose-400'
                      }`}
                    >
                      {d.status === 'clue_only' ? 'Clue only' : d.status.replace('_', ' ')}
                    </span>
                  </div>
                  <p className="mt-1.5 text-xs text-slate-600 dark:text-slate-300">{d.notes}</p>
                  {d.decoded_text && (
                    <div className="mt-2 rounded-xl bg-white px-3 py-2 font-mono text-xs text-slate-800 ring-1 ring-slate-200 dark:bg-slate-900 dark:text-slate-200 dark:ring-slate-700">
                      {d.is_clue_only && (
                        <span className="mr-2 rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-bold text-amber-600 dark:text-amber-300">
                          UNVERIFIED CLUE
                        </span>
                      )}
                      {d.decoded_text}
                    </div>
                  )}
                  {d.raw_bits_preview && (
                    <div className="mt-2 truncate font-mono text-[10px] text-slate-400">
                      Raw bits ({d.bit_length}): {d.raw_bits_preview}…
                    </div>
                  )}
                </div>
              ))}
              {s3.honesty_note && (
                <p className="text-[11px] italic text-slate-500 dark:text-slate-400">{s3.honesty_note}</p>
              )}
            </div>
          )}

          {/* Tab: Metadata & C2PA */}
          {activeTab === 'metadata' && (
            <div className="space-y-4">
              {s3.metadata?.clues?.length > 0 && (
                <div className="rounded-2xl border border-amber-300/70 bg-amber-50/70 p-3 text-xs text-amber-900 dark:border-amber-500/30 dark:bg-amber-950/30 dark:text-amber-200">
                  <div className="font-bold">Metadata clues found (NOT pixel-level watermarks):</div>
                  <ul className="mt-1 list-disc pl-4 space-y-0.5">
                    {s3.metadata.clues.map((c, i) => (
                      <li key={i}>{c}</li>
                    ))}
                  </ul>
                </div>
              )}
              <div className="grid gap-3 md:grid-cols-3">
                <div className="rounded-2xl border border-slate-200/80 p-3.5 dark:border-slate-800">
                  <div className="text-xs font-bold text-slate-800 dark:text-white">C2PA Credentials</div>
                  <div className="mt-1 text-xs text-slate-600 dark:text-slate-300">
                    {s3.metadata?.c2pa?.present ? 'Present (metadata clue)' : 'Not detected'}
                  </div>
                  <div className="mt-1 text-[11px] text-slate-400">
                    Method: {s3.metadata?.c2pa?.verified_by || 'n/a'}
                  </div>
                  {s3.metadata?.c2pa?.claim_generator && (
                    <div className="mt-1.5 text-[11px] font-mono text-indigo-600 dark:text-indigo-300 break-words">
                      {JSON.stringify(s3.metadata.c2pa.claim_generator)}
                    </div>
                  )}
                  {s3.metadata?.c2pa?.note && (
                    <p className="mt-1 text-[11px] text-slate-400">{s3.metadata.c2pa.note}</p>
                  )}
                </div>

                <div className="rounded-2xl border border-slate-200/80 p-3.5 dark:border-slate-800">
                  <div className="text-xs font-bold text-slate-800 dark:text-white">EXIF / PNG Text</div>
                  {Object.keys(s3.metadata?.exif?.tags || {}).length === 0 &&
                  Object.keys(s3.metadata?.exif?.text_chunks || {}).length === 0 ? (
                    <p className="mt-1 text-xs text-slate-400">No EXIF or text chunks found.</p>
                  ) : (
                    <dl className="mt-2 space-y-1 text-[11px]">
                      {Object.entries({
                        ...(s3.metadata?.exif?.tags || {}),
                        ...(s3.metadata?.exif?.text_chunks || {}),
                      })
                        .slice(0, 8)
                        .map(([k, v]) => (
                          <div key={k} className="truncate">
                            <dt className="inline font-semibold text-slate-600 dark:text-slate-300">{k}: </dt>
                            <dd className="inline font-mono text-slate-500 dark:text-slate-400">{String(v)}</dd>
                          </div>
                        ))}
                    </dl>
                  )}
                </div>

                <div className="rounded-2xl border border-slate-200/80 p-3.5 dark:border-slate-800">
                  <div className="text-xs font-bold text-slate-800 dark:text-white">XMP Packet</div>
                  {!s3.metadata?.xmp?.present ? (
                    <p className="mt-1 text-xs text-slate-400">No XMP packet found.</p>
                  ) : (
                    <dl className="mt-2 space-y-1 text-[11px]">
                      {Object.entries(s3.metadata?.xmp?.fields || {}).map(([k, v]) => (
                        <div key={k} className="truncate">
                          <dt className="inline font-semibold text-slate-600 dark:text-slate-300">{k}: </dt>
                          <dd className="inline font-mono text-slate-500 dark:text-slate-400">{String(v)}</dd>
                        </div>
                      ))}
                    </dl>
                  )}
                </div>
              </div>
              <p className="text-[11px] text-slate-400">{s3.metadata?.disclaimer}</p>
            </div>
          )}

          {/* Tab: LSB Planes */}
          {activeTab === 'lsb' && s3.lsb && (
            <div className="space-y-4">
              <div className="flex flex-wrap gap-1.5">
                {LSB_TABS.map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setLsbPlane(t.id)}
                    className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                      lsbPlane === t.id
                        ? 'bg-teal-500 text-white'
                        : 'bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300'
                    }`}
                  >
                    {t.label}
                  </button>
                ))}
              </div>
              <div className="grid gap-4 md:grid-cols-2">
                <div className="overflow-hidden rounded-2xl border border-slate-200 bg-black dark:border-slate-700">
                  <img
                    src={s3.lsb.images?.[lsbPlane]}
                    alt={`LSB plane visualization ${lsbPlane}`}
                    className="pixelated h-72 w-full object-contain"
                  />
                </div>
                <div className="space-y-3">
                  <div className="grid grid-cols-2 gap-2.5">
                    <MetricCard label="Bit-0 Ones Ratio" value={s3.lsb.stats?.bit0_ones_ratio} sub="Ideal random ≈ 0.500" />
                    <MetricCard label="Bit-0 Entropy" value={s3.lsb.stats?.bit0_entropy} sub="Max = 1.000000" />
                    <MetricCard label="PoV χ² / bin" value={s3.lsb.stats?.pov_chi2_per_bin} sub="Lower = balanced pairs" />
                    <MetricCard
                      label="R / G / B Bias"
                      value={`${s3.lsb.stats?.channel_ones_ratio?.red?.toFixed(2)}/${s3.lsb.stats?.channel_ones_ratio?.green?.toFixed(2)}/${s3.lsb.stats?.channel_ones_ratio?.blue?.toFixed(2)}`}
                      sub="Per-channel bit-0 mean"
                    />
                  </div>
                  <div className="rounded-2xl border border-slate-200/80 bg-slate-50/70 p-3 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-950/40 dark:text-slate-300">
                    <div className="mb-1 font-bold text-slate-700 dark:text-slate-200">Interpretation (clue only)</div>
                    {(s3.lsb.clues || []).map((c, i) => (
                      <p key={i}>{c}</p>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Tab: FFT Frequency Spectrum */}
          {activeTab === 'fft' && s3.fft && (
            <div className="grid gap-4 md:grid-cols-2">
              <div className="overflow-hidden rounded-2xl border border-slate-200 bg-black dark:border-slate-700">
                <img
                  src={s3.fft.image}
                  alt="2D FFT log-magnitude frequency spectrum"
                  className="h-72 w-full object-contain"
                />
              </div>
              <div className="space-y-3">
                <div className="grid grid-cols-3 gap-2">
                  <MetricCard label="Spikes (z>6)" value={s3.fft.stats?.off_axis_spike_count} />
                  <MetricCard label="Peak Z" value={s3.fft.stats?.peak_z_score} />
                  <MetricCard label="Hi/Mid" value={s3.fft.stats?.high_to_mid_freq_ratio} />
                </div>
                <div className="h-40 w-full rounded-2xl border border-slate-200/80 bg-slate-50/60 p-2 dark:border-slate-800 dark:bg-slate-950/40">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={s3.fft.radial_profile || []}>
                      <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
                      <XAxis dataKey="radius_norm" tick={{ fontSize: 10 }} />
                      <YAxis tick={{ fontSize: 10 }} width={34} />
                      <Tooltip contentStyle={{ fontSize: 11, borderRadius: 10 }} />
                      <Area
                        type="monotone"
                        dataKey="mean_log_mag"
                        stroke="#6366f1"
                        fill="#6366f1"
                        fillOpacity={0.22}
                        name="Log Mag"
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
                <div className="rounded-2xl border border-slate-200/80 bg-slate-50/70 p-3 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-950/40 dark:text-slate-300">
                  <div className="mb-1 font-bold">Spectral clues (not decoded content)</div>
                  {(s3.fft.clues || []).map((c, i) => (
                    <p key={i}>{c}</p>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* Tab: Stress Tests */}
          {activeTab === 'stress' && s3.stress_tests && (
            <div className="space-y-4">
              <div className="rounded-2xl border border-indigo-200/70 bg-indigo-50/50 p-3 text-xs text-slate-700 dark:border-indigo-500/25 dark:bg-indigo-950/25 dark:text-slate-200">
                <div className="font-bold">Signal Stability Summary ({s3.stress_tests.asi_metric})</div>
                <ul className="mt-1 list-disc pl-4 space-y-0.5">
                  {(s3.stress_tests.stable_signals || []).map((sig, i) => (
                    <li key={i}>{sig}</li>
                  ))}
                </ul>
              </div>

              <div className="h-52 w-full rounded-2xl border border-slate-200/80 bg-slate-50/60 p-3 dark:border-slate-800 dark:bg-slate-950/40">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={stressChartData} margin={{ bottom: 26 }}>
                    <CartesianGrid strokeDasharray="3 3" strokeOpacity={0.2} />
                    <XAxis
                      dataKey="label"
                      tick={{ fontSize: 9 }}
                      angle={-30}
                      textAnchor="end"
                      interval={0}
                    />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 10 }} width={32} unit="%" />
                    <Tooltip contentStyle={{ fontSize: 11, borderRadius: 10 }} />
                    <Bar dataKey="stabilityPct" name="Peak bit stability / retention (%)" fill="#14b8a6" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>

              <div className="max-h-72 overflow-auto rounded-2xl border border-slate-200 dark:border-slate-800">
                <table className="w-full text-left text-xs">
                  <thead className="sticky top-0 bg-slate-100 text-[11px] font-semibold text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                    <tr>
                      <th className="px-3 py-2">Attack (Table 5)</th>
                      <th className="px-3 py-2 text-right">ASI (LPIPS)</th>
                      <th className="px-3 py-2 text-right">1-SSIM</th>
                      <th className="px-3 py-2 text-right">RMSE</th>
                      <th className="px-3 py-2">Decoders</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {(s3.stress_tests.conditions || []).map((c) => (
                      <tr key={c.label} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                        <td className="px-3 py-2 font-medium text-slate-800 dark:text-slate-100">{c.label}</td>
                        <td className="px-3 py-2 text-right font-mono text-indigo-600 dark:text-indigo-300">
                          {c.asi_lpips != null ? c.asi_lpips.toFixed(4) : 'N/A'}
                        </td>
                        <td className="px-3 py-2 text-right font-mono text-slate-500">{c.one_minus_ssim.toFixed(4)}</td>
                        <td className="px-3 py-2 text-right font-mono text-slate-500">{c.rmse.toFixed(4)}</td>
                        <td className="px-3 py-2">
                          <div className="flex flex-wrap gap-1.5">
                            {Object.entries(c.decoders || {}).map(([did, info]) => (
                              <span
                                key={did}
                                className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold ${
                                  info.detected
                                    ? 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'
                                    : 'bg-slate-200/70 text-slate-600 dark:bg-slate-800 dark:text-slate-400'
                                }`}
                              >
                                {did.replace('imwatermark_', '')}: {info.detected ? 'HIT' : 'miss'}
                                {info.bit_stability_vs_original != null
                                  ? ` ${(info.bit_stability_vs_original * 100).toFixed(0)}%`
                                  : ''}
                              </span>
                            ))}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Assumptions & Honesty Footer */}
      <details className="rounded-2xl border border-slate-200/70 bg-white/60 px-4 py-2.5 text-xs text-slate-500 dark:border-slate-800 dark:bg-slate-900/50 dark:text-slate-400">
        <summary className="cursor-pointer font-semibold text-slate-600 hover:text-indigo-600 dark:text-slate-300">
          Protocol notes &amp; assumptions ({(result.protocol_assumptions || []).length})
        </summary>
        <ul className="mt-2 list-disc space-y-1 pl-4 text-[11px]">
          {(result.protocol_assumptions || []).map((a, i) => (
            <li key={i}>{a}</li>
          ))}
        </ul>
      </details>
    </div>
  );
}
