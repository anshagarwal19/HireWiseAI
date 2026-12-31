import React, { useEffect, useRef, useState } from 'react';
import { Routes, Route, NavLink, useLocation } from 'react-router-dom';
import { LayoutDashboard, FileUp, Users, Calendar, UserCheck, Menu, X, LogOut } from 'lucide-react';
import Dashboard from '../pages/Dashboard';
import UploadAnalyze from '../pages/UploadAnalyze';
import Candidates from '../pages/Candidates';
import Interviews from '../pages/Interviews';
import Onboarding from '../pages/Onboarding';
import { Toaster } from './ui';
import ThemeToggle from './ThemeToggle';
import { useAuth } from '../auth/AuthContext';

export default function Layout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const location = useLocation();
  const mainRef = useRef(null);
  const { user, signOut } = useAuth();

  useEffect(() => {
    mainRef.current?.scrollTo({ top: 0, behavior: 'auto' });
  }, [location.pathname]);

  const navGroups = [
    {
      label: 'Workspace',
      items: [
        { name: 'Dashboard', path: '/', icon: LayoutDashboard },
        { name: 'Upload & Analyze', path: '/upload', icon: FileUp },
      ],
    },
    {
      label: 'Talent Pipeline',
      items: [
        { name: 'Candidates', path: '/candidates', icon: Users },
        { name: 'Interviews', path: '/interviews', icon: Calendar },
        { name: 'Onboarding', path: '/onboarding', icon: UserCheck },
      ],
    },
  ];

  const allNavItems = navGroups.flatMap((group) => group.items);
  const activeItem = allNavItems.find((item) => item.path === location.pathname);

  return (
    <div className="flex h-screen bg-canvas text-ink overflow-hidden">
      <Toaster />

      {/* Mobile overlay backdrop */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-[#202722]/40 backdrop-blur-[2px] lg:hidden animate-fade-in"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Ivory & Forest Editorial Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-50 w-[260px] shrink-0 bg-sidebar border-r border-sidebar-border flex flex-col transform transition-transform duration-200 ease-out lg:translate-x-0 lg:static lg:inset-auto ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        {/* Brand Identity */}
        <div className="flex items-center justify-between h-16 px-5 border-b border-sidebar-border">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-[10px] bg-forest flex items-center justify-center shrink-0 shadow-[0_2px_6px_rgba(23,60,50,0.18)]">
              <svg
                width="18"
                height="18"
                viewBox="0 0 24 24"
                fill="none"
                xmlns="http://www.w3.org/2000/svg"
                aria-hidden="true"
              >
                <rect x="3" y="4" width="6" height="16" rx="1.5" fill="#A8B9A2" />
                <rect x="15" y="4" width="6" height="16" rx="1.5" fill="#FFFEF9" />
                <rect x="9" y="10" width="6" height="4" rx="1" fill="#C5A46D" />
              </svg>
            </div>
            <div className="leading-none">
              <span className="block font-display text-[15px] font-bold tracking-[-0.025em] text-sidebar-text">
                HireWise AI
              </span>
              <span className="block font-display text-[10.5px] font-medium uppercase tracking-[0.08em] text-gold-deep mt-1">
                Talent Intelligence
              </span>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close navigation"
            className="lg:hidden text-sidebar-muted hover:text-sidebar-text p-1.5 rounded-control hover:bg-sidebar-hover transition-colors"
          >
            <X className="w-4 h-4" strokeWidth={1.75} />
          </button>
        </div>

        {/* Grouped Navigation */}
        <nav className="flex-1 overflow-y-auto px-3.5 py-6 space-y-7" aria-label="Main navigation">
          {navGroups.map((group) => (
            <div key={group.label}>
              <p className="px-3 mb-2.5 font-display text-[10.5px] font-semibold uppercase tracking-[0.09em] text-sidebar-muted/85">
                {group.label}
              </p>
              <div className="space-y-1">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  return (
                    <NavLink
                      key={item.path}
                      to={item.path}
                      onClick={() => setSidebarOpen(false)}
                      className={({ isActive }) =>
                        `group relative flex items-center gap-3 px-3.5 py-2.5 rounded-control font-display text-[13.5px] font-medium transition-all duration-150 ${
                          isActive
                            ? 'nav-item-active'
                            : 'text-sidebar-muted hover:bg-sidebar-hover hover:text-sidebar-text'
                        }`
                      }
                    >
                      {({ isActive }) => (
                        <>
                          {isActive && (
                            <span
                              className="absolute left-0 top-2 bottom-2 w-[3px] rounded-r-full bg-gold"
                              aria-hidden="true"
                            />
                          )}
                          <Icon
                            className={`w-[17px] h-[17px] shrink-0 transition-colors ${
                              isActive
                                ? 'text-gold'
                                : 'text-sidebar-muted group-hover:text-forest'
                            }`}
                            strokeWidth={isActive ? 1.85 : 1.6}
                          />
                          <span className="truncate">{item.name}</span>
                        </>
                      )}
                    </NavLink>
                  );
                })}
              </div>
            </div>
          ))}
        </nav>

        {/* Quiet Workspace Footer */}
        <div className="p-3.5 border-t border-sidebar-border">
          <div className="flex items-center gap-3 px-3 py-2.5 rounded-[10px] bg-surface/80 border border-sidebar-border">
            <div className="w-8 h-8 rounded-full bg-forest text-[#FFFEF9] dark:text-[#101613] flex items-center justify-center font-display text-[11px] font-semibold shrink-0 ring-1 ring-gold/40">
              HW
            </div>
            <div className="min-w-0 leading-tight">
              <p className="font-display text-[13px] font-semibold text-sidebar-text truncate">
                Hiring Workspace
              </p>
              <p className="text-[11px] text-sidebar-muted truncate mt-0.5">
                Enterprise Edition
              </p>
            </div>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex flex-col flex-1 h-full min-w-0 overflow-hidden bg-canvas">
        {/* Topbar */}
        <header className="glass-topbar sticky top-0 flex items-center justify-between h-16 px-5 sm:px-6 lg:px-10 border-b border-hairline z-20 shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open navigation"
              className="lg:hidden text-muted hover:text-forest p-1.5 -ml-1.5 rounded-control hover:bg-stone transition-colors"
            >
              <Menu className="w-5 h-5" strokeWidth={1.6} />
            </button>
            <nav aria-label="Breadcrumb" className="flex items-center gap-2 font-display text-[13.5px] min-w-0">
              <span className="text-muted hidden sm:inline font-medium">HireWise</span>
              <span className="text-muted/45 hidden sm:inline">/</span>
              <span className="font-semibold text-ink truncate">
                {activeItem?.name || 'Overview'}
              </span>
            </nav>
          </div>
          <div className="flex items-center gap-3">
            <span className="hidden md:inline-flex items-center gap-2 px-3 py-1 rounded-full bg-surface border border-hairline font-display text-[11px] font-medium text-muted tracking-[0.02em]">
              <span className="w-1.5 h-1.5 rounded-full bg-success" />
              Automated Hiring Platform
            </span>
            <ThemeToggle />
            <span className="hidden sm:block max-w-[180px] truncate text-xs text-muted">
              {user?.email}
            </span>
            <button
              type="button"
              onClick={() => signOut().catch((error) => console.error('Sign out failed:', error))}
              aria-label="Sign out"
              title="Sign out"
              className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-hairline text-muted hover:bg-rust-soft hover:text-rust"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </header>

        {/* Page Views */}
        <main ref={mainRef} className="flex-1 overflow-y-auto px-5 py-7 sm:px-6 lg:px-10 lg:py-9">
          <div className="max-w-[1360px] mx-auto animate-fade-in" key={location.pathname}>
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/upload" element={<UploadAnalyze />} />
              <Route path="/candidates" element={<Candidates />} />
              <Route path="/interviews" element={<Interviews />} />
              <Route path="/onboarding" element={<Onboarding />} />
            </Routes>
          </div>
        </main>
      </div>
    </div>
  );
}
