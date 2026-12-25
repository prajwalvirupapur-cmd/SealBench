import React from 'react';
import { X, CheckCircle2, Clock3, AlertTriangle } from 'lucide-react';

export function MethodsModal({ open, onClose, methodsData }) {
  if (!open) return null;
  const methods = methodsData?.sealbench_methods || [];
  const pub = methodsData?.public_decoders || [];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-label="SealBench methods and connected decoders"
      onClick={onClose}
    >
      <div
        className="max-h-[85vh] w-full max-w-2xl overflow-hidden rounded-3xl border border-slate-200 bg-white shadow-2xl dark:border-slate-700 dark:bg-[#0f1629]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4 dark:border-slate-800">
          <div>
            <h2 className="text-base font-bold text-slate-900 dark:text-white">
              Connected Decoders &amp; SealBench Methods
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Table 2 of the SealBench paper (11 post-hoc + 4 in-generation)
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl p-1.5 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
            aria-label="Close modal"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="max-h-[70vh] overflow-y-auto p-5 space-y-5">
          {methodsData?.demo_mode && (
            <div className="flex items-start gap-2.5 rounded-2xl border border-amber-300/70 bg-amber-50 p-3.5 text-xs text-amber-900 dark:border-amber-500/30 dark:bg-amber-950/30 dark:text-amber-200">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <div>
                <strong>Demo mode active:</strong> {methodsData.demo_reason}
              </div>
            </div>
          )}

          <div>
            <h3 className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-400">
              Public Fallback &amp; Active Decoders
            </h3>
            <div className="grid gap-2 sm:grid-cols-2">
              {pub.map((d) => (
                <div
                  key={d.id}
                  className="flex items-center justify-between rounded-xl border border-slate-200 px-3 py-2 text-xs dark:border-slate-800"
                >
                  <div>
                    <div className="font-semibold text-slate-800 dark:text-slate-100">{d.name}</div>
                    <div className="text-[11px] text-slate-500 dark:text-slate-400">{d.status}</div>
                  </div>
                  {d.available ? (
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-500" />
                  ) : (
                    <Clock3 className="h-4 w-4 shrink-0 text-amber-500" />
                  )}
                </div>
              ))}
            </div>
          </div>

          <div>
            <h3 className="mb-2 text-xs font-bold uppercase tracking-wider text-slate-400">
              15 SealBench Benchmark Methods
            </h3>
            <div className="overflow-x-auto rounded-2xl border border-slate-200 dark:border-slate-800">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-[11px] font-semibold text-slate-500 dark:bg-slate-800/60 dark:text-slate-400">
                  <tr>
                    <th className="px-3 py-2">Method</th>
                    <th className="px-3 py-2">Family</th>
                    <th className="px-3 py-2">Bits</th>
                    <th className="px-3 py-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {methods.map((m) => (
                    <tr key={m.id}>
                      <td className="px-3 py-2 font-semibold text-slate-800 dark:text-slate-100">{m.name}</td>
                      <td className="px-3 py-2 text-slate-500 dark:text-slate-400">{m.family}</td>
                      <td className="px-3 py-2 font-mono text-slate-600 dark:text-slate-300">{m.bits}</td>
                      <td className="px-3 py-2">
                        {m.connected ? (
                          <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/10 px-2 py-0.5 text-[10px] font-semibold text-emerald-600 dark:text-emerald-400">
                            Connected
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-medium text-slate-500 dark:bg-slate-800 dark:text-slate-400">
                            Weights/keys missing
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <p className="text-[11px] text-slate-500 dark:text-slate-400">
            Paper calibration rule: pooled negatives at target FPR = {((methodsData?.target_fpr ?? 0.01) * 100).toFixed(0)}%;
            reported bit-accuracy thresholds for the 7 sentence-capable post-hoc methods fall in{' '}
            <code className="rounded bg-slate-100 px-1 py-0.5 font-mono dark:bg-slate-800">
              [{methodsData?.calibration_threshold_range?.join(', ') || '0.57, 0.65'}]
            </code>.
          </p>
        </div>
      </div>
    </div>
  );
}
