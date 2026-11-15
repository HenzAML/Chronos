import { NavLink, Outlet } from 'react-router-dom'
import { signOut, useMe } from '../auth'

export interface NavItem { to: string; label: string; end?: boolean }

export default function Layout({ nav }: { nav: NavItem[] }) {
  const me = useMe()
  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <img src="/chronos-wordmark.svg" alt="Chronos" />
          <small>An Automated Timetabling Solution</small>
        </div>
        <nav>
          {nav.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.end}
              className={({ isActive }) => `nav-link${isActive ? ' active' : ''}`}>
              {n.label}
            </NavLink>
          ))}
        </nav>
        <div className="whoami">
          <strong>{me.name}</strong>
          <small>{me.role === 'coordinator' ? 'Academic coordinator' : 'Instructor'}</small>
          <button className="btn btn-sm" onClick={signOut}>Sign out</button>
        </div>
        <footer className="sidebar-foot">
          <img src="/chronos-mascot.svg" alt="" />
          <em>Better Schedules for Brighter Futures</em>
          <small>KMUTT • SIT Capstone Project 2026</small>
        </footer>
      </aside>
      <main className="content"><Outlet /></main>
    </div>
  )
}
