import React from 'react';

export function SealLogo({ size = 34, className = '' }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 48 48"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      <defs>
        <linearGradient id="sealGrad1" x1="4" y1="4" x2="44" y2="44" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#14b8a6" />
          <stop offset="52%" stopColor="#6366f1" />
          <stop offset="100%" stopColor="#f43f5e" />
        </linearGradient>
        <linearGradient id="sealGrad2" x1="14" y1="12" x2="34" y2="36" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.98" />
          <stop offset="100%" stopColor="#e0f2fe" stopOpacity="0.9" />
        </linearGradient>
      </defs>
      {/* Rounded hexagon wax-seal body */}
      <path
        d="M21.2 3.6c1.73-1 3.87-1 5.6 0l12.4 7.16c1.73 1 2.8 2.85 2.8 4.85v14.32c0 2-1.07 3.85-2.8 4.85L26.8 41.94c-1.73 1-3.87 1-5.6 0L8.8 34.78C7.07 33.78 6 31.93 6 29.93V15.61c0-2 1.07-3.85 2.8-4.85L21.2 3.6Z"
        fill="url(#sealGrad1)"
      />
      {/* Inner calibration ring */}
      <circle cx="24" cy="22.8" r="10.2" stroke="url(#sealGrad2)" strokeWidth="2.3" strokeDasharray="5 3" />
      {/* Signal wave inside seal */}
      <path
        d="M15.5 22.8h3.2l2.1-4.8 3.2 9.4 2.7-6.4 1.8 1.8h4"
        stroke="#ffffff"
        strokeWidth="2.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {/* Corner verification dot */}
      <circle cx="34.5" cy="14" r="2.2" fill="#fde047" />
    </svg>
  );
}
