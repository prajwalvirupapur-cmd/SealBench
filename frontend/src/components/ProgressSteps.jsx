import React from 'react';
import { Check, Loader2, Circle, ScanSearch, KeyRound, FlaskConical, Image as ImgIcon } from 'lucide-react';

const STEPS = [
  { id: 'preprocessing', label: 'Preprocessing', icon: ImgIcon },
  { id: 'detection', label: 'Detection', icon: ScanSearch },
  { id: 'decoding', label: 'Decoding', icon: KeyRound },
  { id: 'further_analysis', label: 'Further analysis', icon: FlaskConical },
];

export function ProgressSteps({ currentStep, statusMessage, completedSteps = [] }) {
  const activeIdx = STEPS.findIndex((s) => s.id === currentStep);
  const allDone = currentStep === 'complete';

  return (
    <div
      className="animate-fade-slide rounded-2xl border border-slate-200/80 bg-white/90 p-5 shadow-sm backdrop-blur-md dark:border-slate-800 dark:bg-slate-900/80"
      role="status"
      aria-live="polite"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        {STEPS.map((step, idx) => {
          const isDone = allDone || completedSteps.includes(step.id) || (activeIdx > idx);
          const isActive = !allDone && step.id === currentStep;
          const Icon = step.icon;
          return (
            <React.Fragment key={step.id}>
              <div className="flex items-center gap-2.5">
                <div
                  className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-xl transition-all duration-300 ${
                    isDone
                      ? 'bg-emerald-500 text-white shadow-sm shadow-emerald-500/30'
                      : isActive
                        ? 'bg-gradient-to-br from-teal-500 to-indigo-500 text-white shadow-md shadow-indigo-500/30 ring-4 ring-indigo-500/15'
                        : 'bg-slate-100 text-slate-400 dark:bg-slate-800 dark:text-slate-500'
                  }`}
                >
                  {isDone ? (
                    <Check className="h-4 w-4" />
                  ) : isActive ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <Icon className="h-4 w-4" />
                  )}
                </div>
                <div>
                  <div
                    className={`text-xs font-semibold ${
                      isDone
                        ? 'text-emerald-600 dark:text-emerald-400'
                        : isActive
                          ? 'text-indigo-600 dark:text-indigo-300'
                          : 'text-slate-400 dark:text-slate-500'
                    }`}
                  >
                    {step.label}
                  </div>
                  <div className="text-[10px] text-slate-400 dark:text-slate-500">
                    {isDone ? 'Done' : isActive ? 'Running…' : 'Queued'}
                  </div>
                </div>
              </div>
              {idx < STEPS.length - 1 && (
                <div className="hidden h-0.5 flex-1 rounded-full bg-slate-200 dark:bg-slate-800 sm:block overflow-hidden">
                  <div
                    className={`h-full rounded-full bg-gradient-to-r from-teal-500 to-indigo-500 transition-all duration-500 ${
                      isDone ? 'w-full' : isActive ? 'w-1/2 animate-pulse-soft' : 'w-0'
                    }`}
                  />
                </div>
              )}
            </React.Fragment>
          );
        })}
      </div>
      {statusMessage && (
        <div className="mt-4 flex items-center gap-2 rounded-xl bg-slate-50 px-3 py-2 text-xs text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
          <Circle className="h-2 w-2 fill-indigo-500 text-indigo-500 animate-pulse" />
          {statusMessage}
        </div>
      )}
    </div>
  );
}
