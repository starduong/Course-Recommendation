import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import {
  Bookmark, BrainCircuit, Compass, History, LayoutDashboard, LogOut, Menu as MenuIcon, Search, Shield, Sparkles, UserRound, X,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { useAuth } from '@/hooks/useAuth'
import { api } from '@/api/endpoints'
import { Menu, clsx, fmt } from '@/components/ui'

export function Logo({ light, collapsed }: { light?: boolean; collapsed?: boolean }) {
  return (
    <Link to="/" className="flex shrink-0 items-center gap-2" aria-label="CourseRec AI">
      <img src="/favicon.svg" className="h-8 w-8 shrink-0" alt="" />
      {!collapsed && <span className={clsx('max-[380px]:hidden text-[19px] font-extrabold tracking-tight', light ? 'text-white' : 'text-brand-600')}>CourseRec<span className={light ? 'text-white/70' : 'text-ink'}> AI</span></span>}
    </Link>
  )
}

type NavItem = { to: string; label: string; icon: LucideIcon }

const BASE_NAV: NavItem[] = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/recommendations', label: 'Recommendations', icon: Sparkles },
  { to: '/search', label: 'Semantic Search', icon: Search },
  { to: '/courses', label: 'Courses', icon: Compass },
  { to: '/saved', label: 'Saved', icon: Bookmark },
  { to: '/history', label: 'Learning History', icon: History },
  { to: '/profile', label: 'User Profile', icon: UserRound },
  { to: '/insights', label: 'Pipeline Insights', icon: BrainCircuit },
]

export function AppLayout() {
  const { user, logout } = useAuth()
  const nav = useNavigate()
  const loc = useLocation()
  const [open, setOpen] = useState(false)
  useEffect(() => { setOpen(false) }, [loc.pathname])

  const health = useQuery({ queryKey: ['health'], queryFn: api.health, refetchInterval: 30_000, retry: false })
  const ok = health.data?.status === 'ok' && health.data.encoder.ready
  const healthText = health.isError ? 'Server unreachable' : ok ? 'AI engine ready' : 'Loading BGE-M3…'

  const items: NavItem[] = [...BASE_NAV, ...(user?.role === 'admin' ? [{ to: '/admin', label: 'Admin', icon: Shield }] : [])]
  const initial = fmt.initial(user?.full_name)
  const doLogout = () => { logout(); nav('/') }

  const searchForm = (
    <form className="w-full" role="search"
      onSubmit={(e) => { e.preventDefault(); const q = new FormData(e.currentTarget).get('q') as string; if (q?.trim()) nav(`/search?q=${encodeURIComponent(q.trim())}`) }}>
      <div className="flex h-11 items-center overflow-hidden rounded-full border border-slate-300 bg-white pl-4 transition-colors focus-within:border-brand-600 focus-within:ring-[3px] focus-within:ring-brand-500/15 hover:border-slate-400">
        <input name="q" placeholder="What do you want to learn?" aria-label="Semantic Search"
          className="h-full min-w-0 flex-1 bg-transparent text-sm placeholder:text-slate-500 focus:outline-none" />
        <button type="submit" aria-label="Search" className="m-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-600 text-white transition-colors hover:bg-brand-700">
          <Search className="h-4 w-4" />
        </button>
      </div>
    </form>
  )

  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white">
        <div className="mx-auto flex h-16 max-w-7xl items-center gap-4 px-4 sm:px-6 lg:px-8">
          <button className="-ml-1 rounded-lg p-2 text-slate-600 hover:bg-slate-100 lg:hidden" onClick={() => setOpen(!open)} aria-label="Open menu">
            {open ? <X className="h-5 w-5" /> : <MenuIcon className="h-5 w-5" />}
          </button>
          <Logo />
          <Link to="/courses" className="ml-2 hidden h-10 shrink-0 items-center rounded-md bg-brand-600 px-4 text-sm font-semibold text-white transition-colors hover:bg-brand-700 md:inline-flex">Explore</Link>
          <div className="hidden max-w-xl flex-1 md:block">{searchForm}</div>
          <div className="ml-auto flex items-center gap-2">
            <span className="hidden items-center gap-1.5 rounded-full bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-600 xl:inline-flex" title={healthText}>
              <span className={clsx('h-2 w-2 rounded-full', health.isError ? 'bg-rose-500' : ok ? 'bg-emerald-500' : 'animate-pulse bg-amber-400')} />{healthText}
            </span>
            <Link to="/saved" aria-label="Saved" title="Saved" className="hidden rounded-full p-2 text-slate-600 transition-colors hover:bg-brand-50 hover:text-brand-700 sm:block"><Bookmark className="h-5 w-5" /></Link>
            <Menu align="right" items={[
              { label: 'User Profile', icon: <UserRound />, onClick: () => nav('/profile') },
              { label: 'Learning History', icon: <History />, onClick: () => nav('/history') },
              { label: 'Log out', icon: <LogOut />, onClick: doLogout, danger: true },
            ]} trigger={
              <button className="flex items-center gap-2.5 rounded-full py-1 pl-1 pr-1 transition-colors hover:bg-slate-100 sm:pr-3" aria-label="Account menu">
                <span className="flex h-9 w-9 items-center justify-center rounded-full bg-gradient-to-br from-brand-600 to-violet-600 text-sm font-bold text-white">{initial}</span>
                <span className="hidden text-left sm:block">
                  <span className="block max-w-[150px] truncate text-[13px] font-semibold leading-tight text-ink">{user?.full_name}</span>
                  <span className="block text-2xs leading-tight text-slate-500">{user?.role === 'admin' ? 'Administrator' : user?.is_dataset_user ? 'Learner · dataset' : 'Learner'}</span>
                </span>
              </button>
            } />
          </div>
        </div>
        <nav className="mx-auto hidden max-w-7xl gap-6 overflow-x-auto px-4 scrollbar-none sm:px-6 lg:flex lg:px-8" aria-label="Main">
          {items.map(({ to, label, icon: I }) => (
            <NavLink key={to} to={to}
              className={({ isActive }) => clsx('flex h-11 shrink-0 items-center gap-2 border-b-[3px] text-[13px] font-semibold transition-colors',
                isActive ? 'border-brand-600 text-brand-700' : 'border-transparent text-slate-600 hover:text-ink')}>
              <I className="h-4 w-4" />{label}
            </NavLink>
          ))}
        </nav>
      </header>

      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/30" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 flex w-72 animate-fade-in flex-col bg-white shadow-lift">
            <div className="flex h-16 items-center px-5"><Logo /></div>
            <div className="px-4 pb-3 md:hidden">{searchForm}</div>
            <nav className="flex-1 space-y-0.5 overflow-y-auto px-3 pb-4" aria-label="Main">
              {items.map(({ to, label, icon: I }) => (
                <NavLink key={to} to={to}
                  className={({ isActive }) => clsx('flex h-10 items-center gap-3 rounded-lg px-3 text-sm font-semibold transition-colors',
                    isActive ? 'bg-brand-50 text-brand-700' : 'text-slate-600 hover:bg-slate-50 hover:text-ink')}>
                  <I className="h-4 w-4" />{label}
                </NavLink>
              ))}
            </nav>
            <div className="flex items-center gap-2 border-t border-slate-100 px-5 py-3 text-xs text-slate-500">
              <span className={clsx('h-2 w-2 rounded-full', health.isError ? 'bg-rose-500' : ok ? 'bg-emerald-500' : 'animate-pulse bg-amber-400')} />{healthText}
            </div>
          </aside>
        </div>
      )}

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8 lg:py-8"><Outlet /></main>
      <footer className="border-t border-slate-200 bg-white py-6 text-center text-xs text-slate-500">
        CourseRec AI · Semantic Course Recommendation System
      </footer>
    </div>
  )
}

export function PublicHeader() {
  const { user } = useAuth()
  return (
    <header className="sticky top-0 z-20 border-b border-slate-200 bg-white">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-6">
        <div className="flex items-center gap-8">
          <Logo />
          <nav className="hidden items-center gap-7 text-sm font-semibold text-slate-600 md:flex">
            <Link to="/courses" className="hover:text-brand-700">Courses</Link>
          </nav>
        </div>
        <div className="flex items-center gap-2">
          {user ? <Link to="/dashboard" className="inline-flex h-10 items-center rounded-md bg-brand-600 px-4 text-sm font-semibold text-white hover:bg-brand-700">Open app</Link> : (<>
            <Link to="/login" className="inline-flex h-10 items-center whitespace-nowrap rounded-md px-3 text-sm sm:px-4 font-semibold text-brand-700 hover:bg-brand-50">Log in</Link>
            <Link to="/register" className="inline-flex h-10 items-center whitespace-nowrap rounded-md bg-brand-600 px-3 text-sm sm:px-4 font-semibold text-white hover:bg-brand-700">Join for free</Link>
          </>)}
        </div>
      </div>
    </header>
  )
}
