import React, { useEffect, useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import { AiStatus, getAiStatus } from '../services/aiService';
import { checkHealth } from '../services/api';
import { StatusBadge } from './StatusBadge';

interface NavItem {
  to: string;
  label: string;
  end?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { to: '/dataset', label: 'Dataset Browser' },
  { to: '/revisions', label: 'Drawings Comparison' },
  { to: '/supplementary', label: 'Drawing Details' },
  { to: '/corrections', label: 'History' },
];

export const AppLayout: React.FC = () => {
  const [apiStatus, setApiStatus] = useState<'checking' | 'ok' | 'error'>('checking');
  const [aiStatus, setAiStatus] = useState<AiStatus | null>(null);

  useEffect(() => {
    let cancelled = false;
    checkHealth()
      .then((res) => {
        if (!cancelled) {
          setApiStatus(res.status === 'ok' ? 'ok' : 'error');
        }
      })
      .catch(() => {
        if (!cancelled) {
          setApiStatus('error');
        }
      });

    getAiStatus()
      .then((res) => {
        if (!cancelled) {
          setAiStatus(res);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setAiStatus(null);
        }
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <span className="text-lg font-bold tracking-tight text-slate-900">
              CAD Drawing Analyzer
            </span>
            <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
              FloorPlanCAD POC
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600">
            <div className="flex items-center gap-1.5">
              <span>API:</span>
              {apiStatus === 'checking' && <StatusBadge status="pending" label="Checking" />}
              {apiStatus === 'ok' && <StatusBadge status="ok" label="Connected" />}
              {apiStatus === 'error' && <StatusBadge status="error" label="Offline" />}
            </div>
            {aiStatus && (
              <div className="flex items-center gap-1.5">
                <span>AI:</span>
                {aiStatus.configured ? (
                  <StatusBadge
                    status="ok"
                    label={`Gemini (${aiStatus.model})`}
                  />
                ) : (
                  <StatusBadge status="pending" label="Gemini Off" />
                )}
              </div>
            )}
          </div>
        </div>

        <nav
          aria-label="Primary navigation"
          className="mx-auto flex max-w-7xl gap-1 overflow-x-auto px-4 sm:px-6"
        >
          {NAV_ITEMS.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className={({ isActive }) =>
                `whitespace-nowrap border-b-2 px-3 py-2.5 text-sm font-medium transition-colors ${
                  isActive
                    ? 'border-indigo-600 text-indigo-600'
                    : 'border-transparent text-slate-600 hover:border-slate-300 hover:text-slate-900'
                }`
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        <Outlet />
      </main>
    </div>
  );
};
