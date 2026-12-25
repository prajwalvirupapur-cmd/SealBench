import React, { useEffect, useRef, useState } from 'react';
import {
  Camera,
  ChevronDown,
  ChevronUp,
  ImagePlus,
  Send,
  Sparkles,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import { generateSampleWatermarked } from '../utils/api';

const MAX_BYTES = 10 * 1024 * 1024;
const ALLOWED_TYPES = ['image/png', 'image/jpeg', 'image/webp'];

function validateFile(file) {
  if (!file) return 'No file selected.';
  const extOk = /\.(png|jpe?g|webp)$/i.test(file.name || '');
  if (!ALLOWED_TYPES.includes(file.type) && !extOk) {
    return 'Unsupported format. Please use PNG, JPG, or WEBP.';
  }
  if (file.size > MAX_BYTES) {
    return `File is ${(file.size / (1024 * 1024)).toFixed(1)} MB (max 10 MB).`;
  }
  return null;
}

export function Composer({ onSubmit, disabled, compact = false }) {
  const [selectedFile, setSelectedFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [dragActive, setDragActive] = useState(false);
  const [error, setError] = useState(null);

  // Optional Benchmark / Reference Check drawer
  const [showRef, setShowRef] = useState(false);
  const [referenceFile, setReferenceFile] = useState(null);
  const [expectedMessage, setExpectedMessage] = useState('');
  const [qaJson, setQaJson] = useState('');
  const [runStressOnDetected, setRunStressOnDetected] = useState(false);

  // Camera modal
  const [cameraOpen, setCameraOpen] = useState(false);
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const fileInputRef = useRef(null);
  const refInputRef = useRef(null);
  const [generatingSample, setGeneratingSample] = useState(false);

  const attachFile = (file) => {
    const err = validateFile(file);
    if (err) {
      setError(err);
      return;
    }
    setError(null);
    setSelectedFile(file);
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl(URL.createObjectURL(file));
  };

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
      }
    };
  }, [previewUrl]);

  // Global clipboard paste support (Ctrl+V / Cmd+V)
  useEffect(() => {
    const handlePaste = (e) => {
      const items = e.clipboardData?.items;
      if (!items) return;
      for (const item of items) {
        if (item.type.startsWith('image/')) {
          const f = item.getAsFile();
          if (f) {
            e.preventDefault();
            attachFile(f);
            break;
          }
        }
      }
    };
    window.addEventListener('paste', handlePaste);
    return () => window.removeEventListener('paste', handlePaste);
  });

  const openCamera = async () => {
    setError(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setError('Camera access is not supported in this browser.');
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'environment' },
        audio: false,
      });
      streamRef.current = stream;
      setCameraOpen(true);
      setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          videoRef.current.play().catch(() => {});
        }
      }, 60);
    } catch (err) {
      setError(`Could not access camera: ${err.message}`);
    }
  };

  const closeCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraOpen(false);
  };

  const capturePhoto = () => {
    const video = videoRef.current;
    if (!video) return;
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0);
    canvas.toBlob(
      (blob) => {
        if (blob) {
          const file = new File([blob], `camera-capture-${Date.now()}.png`, { type: 'image/png' });
          attachFile(file);
        }
        closeCamera();
      },
      'image/png'
    );
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragActive(false);
    const f = e.dataTransfer?.files?.[0];
    if (f) attachFile(f);
  };

  const handleSend = () => {
    if (!selectedFile || disabled) return;
    onSubmit({
      file: selectedFile,
      previewUrl,
      referenceFile,
      expectedMessage,
      qaJson,
      runStressOnDetected,
    });
    setSelectedFile(null);
    setPreviewUrl(null);
  };

  const handleEmbedSample = async () => {
    if (!selectedFile || generatingSample) return;
    setGeneratingSample(true);
    setError(null);
    try {
      const wmFile = await generateSampleWatermarked(selectedFile, 'dwtDct', 'sealtest');
      setReferenceFile(selectedFile);
      setExpectedMessage('sealtest');
      setQaJson(JSON.stringify([{ question: 'what tag is embedded?', answer: 'sealtest' }]));
      setRunStressOnDetected(true);
      setShowRef(true);
      attachFile(wmFile);
    } catch (err) {
      setError(err.message);
    } finally {
      setGeneratingSample(false);
    }
  };

  return (
    <div className="w-full">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={handleDrop}
        className={`relative overflow-hidden rounded-3xl border-2 bg-white/95 shadow-xl shadow-slate-900/5 backdrop-blur-xl transition-all duration-200 dark:bg-[#111932]/95 dark:shadow-black/30 ${
          dragActive
            ? 'border-indigo-500 ring-4 ring-indigo-500/20 scale-[1.01]'
            : 'border-slate-200/90 hover:border-indigo-300 dark:border-slate-700/80 dark:hover:border-indigo-500/50'
        }`}
      >
        {/* Top gradient hairline */}
        <div className="h-1 w-full bg-gradient-to-r from-teal-400 via-indigo-500 to-rose-400 opacity-85" />

        <div className={compact ? 'p-3 sm:p-4' : 'p-4 sm:p-6'}>
          {!selectedFile ? (
            <div className="flex flex-col items-center justify-center py-3 text-center sm:py-5">
              <div
                className={`mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-teal-500/15 via-indigo-500/15 to-rose-500/15 text-indigo-600 dark:text-indigo-300 ${
                  compact ? 'hidden sm:flex' : 'animate-float-slow'
                }`}
              >
                <ImagePlus className="h-6 w-6" />
              </div>
              <p className="text-sm font-semibold text-slate-800 dark:text-slate-100">
                Drop an image here, paste (<kbd className="rounded border border-slate-300 bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] dark:border-slate-600 dark:bg-slate-800">Ctrl+V</kbd>), upload, or snap a photo
              </p>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                PNG, JPG, or WEBP · Max 10 MB · Deleted immediately after processing
              </p>
            </div>
          ) : (
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
              <div className="relative shrink-0">
                <img
                  src={previewUrl}
                  alt="Selected preview"
                  className="h-24 w-24 rounded-2xl object-cover ring-2 ring-indigo-500/30 shadow-md"
                />
                <button
                  type="button"
                  onClick={() => {
                    setSelectedFile(null);
                    if (previewUrl) URL.revokeObjectURL(previewUrl);
                    setPreviewUrl(null);
                  }}
                  aria-label="Remove selected image"
                  className="absolute -right-2 -top-2 flex h-6 w-6 items-center justify-center rounded-full bg-rose-500 text-white shadow hover:bg-rose-600"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
              <div className="min-w-0 flex-1">
                <div className="truncate text-sm font-bold text-slate-900 dark:text-white">
                  {selectedFile.name}
                </div>
                <div className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                  {(selectedFile.size / 1024).toFixed(1)} KB · {selectedFile.type || 'image'}
                </div>
                <div className="mt-2 flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={handleEmbedSample}
                    disabled={generatingSample || disabled}
                    className="inline-flex items-center gap-1.5 rounded-full bg-teal-500/10 px-2.5 py-1 text-[11px] font-semibold text-teal-700 transition hover:bg-teal-500/20 dark:text-teal-300"
                  >
                    <Sparkles className="h-3 w-3" />
                    {generatingSample ? 'Embedding…' : 'Create DWT-DCT watermarked test copy'}
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* Action bar */}
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-3 dark:border-slate-800/80">
            <div className="flex flex-wrap items-center gap-2">
              <input
                ref={fileInputRef}
                type="file"
                accept="image/png,image/jpeg,image/webp"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) attachFile(f);
                  e.target.value = '';
                }}
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                disabled={disabled}
                className="inline-flex items-center gap-1.5 rounded-xl bg-slate-100 px-3 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
              >
                <Upload className="h-3.5 w-3.5" />
                Upload
              </button>
              <button
                type="button"
                onClick={openCamera}
                disabled={disabled}
                className="inline-flex items-center gap-1.5 rounded-xl bg-slate-100 px-3 py-2 text-xs font-semibold text-slate-700 transition hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
              >
                <Camera className="h-3.5 w-3.5" />
                Camera
              </button>
              <button
                type="button"
                onClick={() => setShowRef((v) => !v)}
                className="inline-flex items-center gap-1 rounded-xl px-2.5 py-2 text-xs font-medium text-slate-500 transition hover:bg-slate-100 hover:text-indigo-600 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-indigo-300"
                aria-expanded={showRef}
              >
                Reference check
                {showRef ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
              </button>
            </div>

            <button
              type="button"
              onClick={handleSend}
              disabled={!selectedFile || disabled}
              className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-teal-500 via-indigo-500 to-rose-500 px-4 py-2 text-xs font-bold text-white shadow-md shadow-indigo-500/25 transition-all hover:scale-[1.02] hover:shadow-lg disabled:cursor-not-allowed disabled:opacity-45 disabled:hover:scale-100"
            >
              <Send className="h-3.5 w-3.5" />
              {disabled ? 'Analyzing…' : 'Analyze image'}
            </button>
          </div>

          {/* Collapsible Reference / Benchmark Check Drawer */}
          {showRef && (
            <div className="mt-3 rounded-2xl border border-indigo-200/70 bg-indigo-50/40 p-3.5 text-xs dark:border-indigo-500/25 dark:bg-indigo-950/25">
              <p className="mb-2.5 text-[11px] text-slate-600 dark:text-slate-300">
                Optional: provide the unattacked original image, expected message, and stored questions to compute true <strong>ASI (LPIPS)</strong>, <strong>bit accuracy</strong>, and <strong>QSR</strong>.
              </p>
              <div className="grid gap-2.5 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block font-semibold text-slate-700 dark:text-slate-200">
                    Unattacked reference image
                  </label>
                  <input
                    ref={refInputRef}
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    className="hidden"
                    onChange={(e) => setReferenceFile(e.target.files?.[0] || null)}
                  />
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => refInputRef.current?.click()}
                      className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-[11px] font-medium hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:hover:bg-slate-800"
                    >
                      {referenceFile ? referenceFile.name : 'Choose reference…'}
                    </button>
                    {referenceFile && (
                      <button
                        type="button"
                        onClick={() => setReferenceFile(null)}
                        className="text-rose-500 hover:underline"
                        aria-label="Clear reference image"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                </div>
                <div>
                  <label className="mb-1 block font-semibold text-slate-700 dark:text-slate-200">
                    Expected watermark message
                  </label>
                  <input
                    type="text"
                    value={expectedMessage}
                    onChange={(e) => setExpectedMessage(e.target.value)}
                    placeholder="e.g. sealtest"
                    className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-[11px] dark:border-slate-700 dark:bg-slate-900"
                  />
                </div>
              </div>
              <div className="mt-2.5">
                <label className="mb-1 block font-semibold text-slate-700 dark:text-slate-200">
                  Stored QA JSON (for QSR)
                </label>
                <input
                  type="text"
                  value={qaJson}
                  onChange={(e) => setQaJson(e.target.value)}
                  placeholder='[{"question":"what tag?","answer":"sealtest"}]'
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-[11px] dark:border-slate-700 dark:bg-slate-900"
                />
              </div>
              <label className="mt-2.5 flex items-center gap-2 text-[11px] text-slate-600 dark:text-slate-300">
                <input
                  type="checkbox"
                  checked={runStressOnDetected}
                  onChange={(e) => setRunStressOnDetected(e.target.checked)}
                  className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
                />
                Also run Stage 3 forensics &amp; stress tests even when Stage 1 detects a watermark
              </label>
            </div>
          )}

          {error && (
            <div
              role="alert"
              className="mt-3 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700 dark:border-rose-500/30 dark:bg-rose-950/40 dark:text-rose-300"
            >
              {error}
            </div>
          )}
        </div>
      </div>

      {/* Camera modal */}
      {cameraOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-sm"
          role="dialog"
          aria-modal="true"
          aria-label="Camera capture"
        >
          <div className="w-full max-w-md overflow-hidden rounded-3xl border border-slate-700 bg-slate-900 shadow-2xl">
            <div className="flex items-center justify-between border-b border-slate-800 px-4 py-3 text-white">
              <span className="text-sm font-semibold">Capture image</span>
              <button type="button" onClick={closeCamera} className="rounded-lg p-1 hover:bg-slate-800" aria-label="Close camera">
                <X className="h-4 w-4" />
              </button>
            </div>
            <video ref={videoRef} playsInline muted className="aspect-video w-full bg-black object-cover" />
            <div className="flex items-center justify-end gap-2 p-3">
              <button
                type="button"
                onClick={closeCamera}
                className="rounded-xl px-3 py-2 text-xs font-semibold text-slate-300 hover:bg-slate-800"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={capturePhoto}
                className="rounded-xl bg-gradient-to-r from-teal-500 to-indigo-500 px-4 py-2 text-xs font-bold text-white shadow"
              >
                Take photo
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
