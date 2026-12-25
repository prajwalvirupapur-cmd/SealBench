import React, { useEffect, useRef, useState } from 'react';
import { AlertTriangle, Link2, Menu, Moon, Shield, Sun } from 'lucide-react';
import { AnalysisReply } from './components/AnalysisReply';
import { Composer } from './components/Composer';
import { MethodsModal } from './components/MethodsModal';
import { ProgressSteps } from './components/ProgressSteps';
import { SealLogo } from './components/SealLogo';
import { Sidebar } from './components/Sidebar';
import { analyzeImageStream, fetchHealth, fetchMethods, getApiBase, setApiBase } from './utils/api';

const STORAGE_KEY = 'sealbench_history_v1';
const THEME_KEY = 'sealbench_theme';

function loadHistory() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

function makeThumbnail(file) {
  return new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => {
      const img = new Image();
      img.onload = () => {
        const size = 72;
        const canvas = document.createElement('canvas');
        canvas.width = size;
        canvas.height = size;
        const ctx = canvas.getContext('2d');
        const scale = Math.max(size / img.width, size / img.height);
        const sw = img.width * scale;
        const sh = img.height * scale;
        ctx.drawImage(img, (size - sw) / 2, (size - sh) / 2, sw, sh);
        resolve(canvas.toDataURL('image/jpeg', 0.72));
      };
      img.onerror = () => resolve(null);
      img.src = reader.result;
    };
    reader.onerror = () => resolve(null);
    reader.readAsDataURL(file);
  });
}

export default function App() {
  const [dark, setDark] = useState(() => {
    const saved = localStorage.getItem(THEME_KEY);
    if (saved) return saved === 'dark';
    return window.matchMedia?.('(prefers-color-scheme: dark)').matches ?? false;
  });
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [methodsOpen, setMethodsOpen] = useState(false);

  const [health, setHealth] = useState(null);
  const [backendOffline, setBackendOffline] = useState(false);
  const [apiInput, setApiInput] = useState(() => getApiBase());
  const [methodsData, setMethodsData] = useState(null);

  const [history, setHistory] = useState(loadHistory);
  const [activeId, setActiveId] = useState(null);

  // Active live chat turn state
  const [busy, setBusy] = useState(false);
  const [currentStep, setCurrentStep] = useState(null);
  const [completedSteps, setCompletedSteps] = useState([]);
  const [statusMessage, setStatusMessage] = useState('');
  const [errorMsg, setErrorMsg] = useState(null);
  const [liveImagePreview, setLiveImagePreview] = useState(null);
  const [liveFilename, setLiveFilename] = useState('');

  const bottomRef = useRef(null);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark);
    localStorage.setItem(THEME_KEY, dark ? 'dark' : 'light');
  }, [dark]);

  useEffect(() => {
    try {
      // Keep up to 15 compact entries in localStorage
      const trimmed = history.slice(0, 15).map((item) => ({
        ...item,
        // Drop large base64 images from persisted history to stay within localStorage quota
        result: item.result
          ? {
              ...item.result,
              stage3_fallback: item.result.stage3_fallback
                ? {
                    ...item.result.stage3_fallback,
                    lsb: item.result.stage3_fallback.lsb
                      ? { ...item.result.stage3_fallback.lsb, images: {} }
                      : null,
                    fft: item.result.stage3_fallback.fft
                      ? { ...item.result.stage3_fallback.fft, image: null }
                      : null,
                  }
                : null,
            }
          : null,
      }));
      localStorage.setItem(STORAGE_KEY, JSON.stringify(trimmed));
    } catch {
      // Ignore quota errors
    }
  }, [history]);

  const refreshBackend = () => {
    fetchHealth()
      .then((h) => {
        setHealth(h);
        setBackendOffline(false);
      })
      .catch(() => {
        setHealth(null);
        setBackendOffline(true);
      });
    fetchMethods().then(setMethodsData).catch(() => {});
  };

  useEffect(() => {
    refreshBackend();
  }, []);

  const handleSaveApiUrl = (e) => {
    e.preventDefault();
    setApiBase(apiInput);
    refreshBackend();
  };

  const activeEntry = history.find((h) => h.id === activeId) || null;

  const handleNew = () => {
    setActiveId(null);
    setErrorMsg(null);
    setCurrentStep(null);
    setCompletedSteps([]);
    setStatusMessage('');
    setLiveImagePreview(null);
    setLiveFilename('');
  };

  const handleDelete = (id) => {
    setHistory((prev) => prev.filter((item) => item.id !== id));
    if (activeId === id) setActiveId(null);
  };

  const handleSubmit = async (payload) => {
    setBusy(true);
    setErrorMsg(null);
    setActiveId(null);
    setCurrentStep('preprocessing');
    setCompletedSteps([]);
    setStatusMessage('Uploading image for transient analysis…');
    setLiveImagePreview(payload.previewUrl);
    setLiveFilename(payload.file.name);

    const thumbPromise = makeThumbnail(payload.file);

    try {
      const result = await analyzeImageStream(payload, (evt) => {
        if (evt.type === 'progress') {
          setCurrentStep((prev) => {
            if (prev && prev !== evt.step) {
              setCompletedSteps((cs) => (cs.includes(prev) ? cs : [...cs, prev]));
            }
            return evt.step;
          });
          setStatusMessage(evt.message || '');
        }
      });

      const thumbnail = await thumbPromise;
      const entry = {
        id: result.analysis_id,
        filename: payload.file.name,
        timestamp: result.timestamp,
        thumbnail,
        result,
      };
      setHistory((prev) => [entry, ...prev].slice(0, 15));
      setActiveId(entry.id);
      setCurrentStep('complete');
      setTimeout(() => bottomRef.current?.scrollIntoView({ behavior: 'smooth' }), 120);
    } catch (err) {
      setErrorMsg(err.message || 'Analysis failed.');
      setCurrentStep(null);
    } finally {
      setBusy(false);
    }
  };

  const showWelcome = !activeEntry && !busy && !errorMsg;

  return (
    <div className="mesh-bg flex h-screen w-full overflow-hidden">
      <Sidebar
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        history={history}
        activeId={activeId}
        onSelect={(id) => {
          setActiveId(id);
          setErrorMsg(null);
          setBusy(false);
          setCurrentStep(null);
        }}
        onNew={handleNew}
        onDelete={handleDelete}
        onOpenMethods={() => setMethodsOpen(true)}
        health={health}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top bar */}
        <header className="flex items-center justify-between border-b border-slate-200/70 bg-white/75 px-4 py-3 backdrop-blur-md dark:border-slate-800/70 dark:bg-[#0b1020]/75">
          <div className="flex items-center gap-2.5">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              className="rounded-xl p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800 lg:hidden"
              aria-label="Open sidebar"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="flex items-center gap-2 text-sm font-bold text-slate-800 dark:text-slate-100 lg:hidden">
              <SealLogo size={26} />
              SEALBENCH
            </span>
            <div className="hidden items-center gap-2 text-xs text-slate-500 dark:text-slate-400 lg:flex">
              <Shield className="h-3.5 w-3.5 text-teal-500" />
              <span>Zero retention · Uploaded images are deleted after processing</span>
            </div>
          </div>

          <button
            type="button"
            onClick={() => setDark((d) => !d)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200/80 bg-white/80 px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-200 dark:hover:bg-slate-700"
            aria-label={dark ? 'Switch to light mode' : 'Switch to dark mode'}
          >
            {dark ? <Sun className="h-3.5 w-3.5 text-amber-400" /> : <Moon className="h-3.5 w-3.5 text-indigo-500" />}
            <span className="hidden sm:inline">{dark ? 'Light' : 'Dark'}</span>
          </button>
        </header>

        {/* Backend Offline Notice (e.g., static GitHub Pages before backend URL is set) */}
        {backendOffline && (
          <form
            onSubmit={handleSaveApiUrl}
            className="flex flex-wrap items-center justify-between gap-2 border-b border-rose-300/70 bg-rose-50/95 px-4 py-2 text-xs text-rose-900 dark:border-rose-500/30 dark:bg-rose-950/50 dark:text-rose-200"
          >
            <div className="flex items-center gap-2">
              <Link2 className="h-4 w-4 shrink-0 text-rose-600 dark:text-rose-400" />
              <span>
                <strong>Backend not reachable</strong> at <code className="font-mono">{getApiBase()}</code>.
                GitHub Pages hosts the UI only — start the Python backend or paste its hosted URL:
              </span>
            </div>
            <div className="flex items-center gap-1.5">
              <input
                type="text"
                value={apiInput}
                onChange={(e) => setApiInput(e.target.value)}
                placeholder="https://your-backend.onrender.com"
                className="w-56 rounded-lg border border-rose-300 bg-white px-2.5 py-1 font-mono text-[11px] text-slate-800 dark:border-rose-500/40 dark:bg-slate-900 dark:text-slate-100"
              />
              <button
                type="submit"
                className="rounded-lg bg-rose-600 px-2.5 py-1 text-[11px] font-bold text-white hover:bg-rose-700"
              >
                Connect
              </button>
            </div>
          </form>
        )}

        {/* Demo Mode Banner (Honesty Rule) */}
        {(health?.demo_mode !== false) && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-amber-300/70 bg-amber-50/95 px-4 py-2 text-xs text-amber-900 dark:border-amber-500/30 dark:bg-amber-950/50 dark:text-amber-200">
            <div className="flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" />
              <span>
                <strong>Demo mode:</strong> Full SealBench model weights, keys &amp; 100-identity codebooks are not connected. Running publicly installable decoders only.
              </span>
            </div>
            <button
              type="button"
              onClick={() => setMethodsOpen(true)}
              className="rounded-lg bg-amber-500/15 px-2.5 py-1 text-[11px] font-bold text-amber-800 hover:bg-amber-500/25 dark:text-amber-200"
            >
              View status
            </button>
          </div>
        )}

        {/* Main Chat Area */}
        <main className="flex-1 overflow-y-auto px-4 py-6 sm:px-6">
          <div className="mx-auto flex w-full max-w-4xl flex-col gap-6">
            {showWelcome && (
              <div className="animate-fade-slide flex flex-col items-center pt-6 text-center sm:pt-14">
                <SealLogo size={68} className="mb-4 drop-shadow-lg animate-float-slow" />
                <h1 className="text-3xl font-extrabold tracking-tight sm:text-4xl">
                  <span className="bg-gradient-to-r from-teal-500 via-indigo-500 to-rose-500 bg-clip-text text-transparent">
                    SEALBENCH
                  </span>
                </h1>
                <p className="mt-2 max-w-xl text-sm text-slate-600 dark:text-slate-300 sm:text-base">
                  Drop an image as your prompt to detect watermarks, decode payloads, inspect metadata, LSB planes &amp; FFT spectra, and stress-test robustness with real ASI.
                </p>
                <div className="mt-5 flex flex-wrap justify-center gap-2 text-[11px] font-semibold">
                  {['Stage 1: Detection', 'Stage 2: ASI & QSR', 'Stage 3: TrustMark & DWT-DCT', 'EXIF / XMP / C2PA', 'LSB & 2D FFT', '18 Table 5 Stress Tests'].map((pill) => (
                    <span
                      key={pill}
                      className="rounded-full border border-slate-200/80 bg-white/75 px-3 py-1 text-slate-600 shadow-sm dark:border-slate-700/80 dark:bg-slate-900/70 dark:text-slate-300"
                    >
                      {pill}
                    </span>
                  ))}
                </div>
                <div className="mt-8 w-full max-w-2xl">
                  <Composer onSubmit={handleSubmit} disabled={busy} />
                </div>
              </div>
            )}

            {/* Live user prompt bubble */}
            {(busy || activeEntry || errorMsg) && (
              <div className="flex justify-end">
                <div className="flex max-w-md items-center gap-3 rounded-3xl rounded-tr-md bg-gradient-to-r from-indigo-600 to-violet-600 p-3 text-white shadow-lg shadow-indigo-500/20">
                  {(activeEntry?.thumbnail || liveImagePreview) && (
                    <img
                      src={activeEntry?.thumbnail || liveImagePreview}
                      alt="Submitted image"
                      className="h-14 w-14 rounded-2xl object-cover ring-2 ring-white/30"
                    />
                  )}
                  <div className="min-w-0 pr-2">
                    <div className="text-[11px] font-semibold text-indigo-100">Submitted image</div>
                    <div className="truncate text-sm font-bold">
                      {activeEntry?.filename || liveFilename || 'Image prompt'}
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* Live Progress Steps */}
            {busy && (
              <div className="flex items-start gap-3">
                <SealLogo size={30} className="mt-1 shrink-0" />
                <div className="min-w-0 flex-1">
                  <ProgressSteps
                    currentStep={currentStep}
                    completedSteps={completedSteps}
                    statusMessage={statusMessage}
                  />
                </div>
              </div>
            )}

            {/* Error state */}
            {errorMsg && !busy && (
              <div
                role="alert"
                className="flex items-start gap-3 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700 dark:border-rose-500/30 dark:bg-rose-950/40 dark:text-rose-300"
              >
                <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" />
                <div>
                  <div className="font-bold">Analysis failed</div>
                  <p className="mt-0.5 text-xs">{errorMsg}</p>
                </div>
              </div>
            )}

            {/* Active Result Reply */}
            {activeEntry && !busy && (
              <div className="flex items-start gap-3">
                <SealLogo size={30} className="mt-1 hidden shrink-0 sm:block" />
                <div className="min-w-0 flex-1">
                  <AnalysisReply result={activeEntry.result} />
                </div>
              </div>
            )}

            <div ref={bottomRef} />
          </div>
        </main>

        {/* Sticky compact composer once a conversation is active */}
        {!showWelcome && (
          <div className="border-t border-slate-200/70 bg-white/75 px-4 py-3 backdrop-blur-md dark:border-slate-800/70 dark:bg-[#0b1020]/75">
            <div className="mx-auto max-w-4xl">
              <Composer onSubmit={handleSubmit} disabled={busy} compact />
            </div>
          </div>
        )}
      </div>

      <MethodsModal
        open={methodsOpen}
        onClose={() => setMethodsOpen(false)}
        methodsData={methodsData}
      />
    </div>
  );
}
