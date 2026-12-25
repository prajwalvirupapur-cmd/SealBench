import React from 'react';
import { Plus, Trash2, X, ShieldAlert, CheckCircle2, HelpCircle, Cpu, Layers } from 'lucide-react';
import { SealLogo } from './SealLogo';

function verdictBadge(code) {
  if (code === 'watermarked') {
    return {
      icon: CheckCircle2,
      cls: 'text-emerald-600 dark:text-emerald-400 bg-emerald-500/10',
      label: 'Watermarked',
    };
  }
  if (code === 'uncertain') {
    return {
      icon: HelpCircle,
      cls: 'text-amber-600 dark:text-amber-400 bg-amber-500/10',
      label: 'Uncertain',
    };
  }
  return {
    icon: ShieldAlert,
    cls: 'text-indigo-600 dark:text-indigo-300 bg-indigo-500/10',
    label: 'Not detected',
  };
}

export function Sidebar({
  open,
  onClose,
  history,
  activeId,
  onSelect,
  onNew,
  onDelete,
  onOpenMethods,
  health,
}) {
  return (
    <>
      {/* Mobile backdrop */}
      {open && (
        <div
          className="fixed inset-0 z-30 bg-slate-950/40 backdrop-blur-sm lg:hidden"
          onClick={onClose}
          aria-hidden="true"
        />
      )}

      <aside
        aria-label="Analysis history sidebar"
        className={`fixed inset-y-0 left-0 z-40 flex w-72 flex-col border-r border-slate-200/80 bg-white/95 backdrop-blur-xl transition-transform duration-300 ease-out dark:border-slate-800/80 dark:bg-[#0f1629]/95 lg:static lg:translate-x-0 ${
          open ? 'translate-x-0 shadow-2xl' : '-translate-x-full'
        }`}
      >
        {/* Header */}
        <div className="flex items-center justify-between px-4 py-4">
          <div className="flex items-center gap-2.5">
            <SealLogo size={34} />
            <div>
              <div className="text-base font-extrabold tracking-tight bg-gradient-to-r from-teal-500 via-indigo-500 to-rose-500 bg-clip-text text-transparent">
                SEALBENCH
              </div>
              <div className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
                Watermark Inspector
              </div>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800 lg:hidden"
            aria-label="Close sidebar"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* New analysis CTA */}
        <div className="px-3 pb-3">
          <button
            type="button"
            onClick={() => {
              onNew();
              onClose();
            }}
            className="group flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-teal-500 via-indigo-500 to-violet-500 px-4 py-2.5 text-sm font-semibold text-white shadow-md shadow-indigo-500/20 transition-all hover:scale-[1.01] hover:shadow-lg hover:shadow-indigo-500/30 active:scale-[0.99]"
          >
            <Plus className="h-4 w-4 transition-transform group-hover:rotate-90" />
            New analysis
          </button>
        </div>

        {/* History list */}
        <div className="flex-1 overflow-y-auto px-3 py-1">
          <div className="mb-2 px-2 text-[11px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
            Past analyses ({history.length})
          </div>
          {history.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-200 px-3 py-5 text-center text-xs text-slate-400 dark:border-slate-800 dark:text-slate-500">
              Your recent scans appear here locally. No server storage.
            </div>
          ) : (
            <ul className="space-y-1.5">
              {history.map((item) => {
                const badge = verdictBadge(item.result?.stage1_detection?.verdict_code);
                const Icon = badge.icon;
                const isActive = item.id === activeId;
                return (
                  <li key={item.id} className="group relative">
                    <button
                      type="button"
                      onClick={() => {
                        onSelect(item.id);
                        onClose();
                      }}
                      className={`flex w-full items-center gap-2.5 rounded-xl px-2.5 py-2 text-left transition-all ${
                        isActive
                          ? 'bg-indigo-500/10 text-slate-900 ring-1 ring-indigo-500/30 dark:bg-indigo-500/15 dark:text-white'
                          : 'text-slate-700 hover:bg-slate-100/80 dark:text-slate-300 dark:hover:bg-slate-800/60'
                      }`}
                    >
                      {item.thumbnail ? (
                        <img
                          src={item.thumbnail}
                          alt=""
                          className="h-9 w-9 shrink-0 rounded-lg object-cover ring-1 ring-slate-200 dark:ring-slate-700"
                        />
                      ) : (
                        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-slate-100 dark:bg-slate-800">
                          <Icon className="h-4 w-4 text-slate-400" />
                        </div>
                      )}
                      <div className="min-w-0 flex-1 pr-6">
                        <div className="truncate text-xs font-semibold">
                          {item.filename || 'Uploaded image'}
                        </div>
                        <div className="mt-0.5 flex items-center gap-1.5">
                          <span className={`inline-flex items-center gap-1 rounded-full px-1.5 py-0.5 text-[10px] font-semibold ${badge.cls}`}>
                            <Icon className="h-2.5 w-2.5" />
                            {badge.label}
                          </span>
                        </div>
                      </div>
                    </button>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        onDelete(item.id);
                      }}
                      aria-label={`Remove ${item.filename}`}
                      className="absolute right-2 top-1/2 -translate-y-1/2 rounded-lg p-1 text-slate-400 opacity-0 transition hover:bg-rose-500/10 hover:text-rose-500 focus:opacity-100 group-hover:opacity-100"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        {/* Footer system status */}
        <div className="border-t border-slate-200/80 p-3 dark:border-slate-800/80">
          <button
            type="button"
            onClick={onOpenMethods}
            className="flex w-full items-center justify-between rounded-xl bg-slate-100/80 px-3 py-2 text-xs font-medium text-slate-700 transition hover:bg-slate-200/80 dark:bg-slate-800/70 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <span className="flex items-center gap-2">
              <Layers className="h-3.5 w-3.5 text-indigo-500" />
              Connected decoders
            </span>
            <span className="rounded-full bg-indigo-500/15 px-2 py-0.5 font-mono text-[10px] font-bold text-indigo-600 dark:text-indigo-300">
              {health ? `${health.connected_sealbench_count}/${health.total_sealbench_methods}` : '…'}
            </span>
          </button>
          <div className="mt-2 flex items-center gap-1.5 px-1 text-[10px] text-slate-400 dark:text-slate-500">
            <Cpu className="h-3 w-3 shrink-0" />
            <span className="truncate">
              {health
                ? `${health.device.toUpperCase()}${health.gpu_name ? ` · ${health.gpu_name}` : ''} · LPIPS ${health.lpips_available ? 'on' : 'off'}`
                : 'Connecting to backend…'}
            </span>
          </div>
        </div>
      </aside>
    </>
  );
}
