import type { ReactNode } from 'react'
import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { supabase } from './api/supabase'
import { AuthProvider, signOut, useAuth } from './auth'
import Layout from './components/Layout'
import type { NavItem } from './components/Layout'
import { ErrorBox, Spinner } from './components/ui'
import Availability from './instructor/Availability'
import MyCourses from './instructor/MyCourses'
import Profile from './instructor/Profile'
import Constraints from './pages/Constraints'
import Courses from './pages/Courses'
import Dashboard from './pages/Dashboard'
import Instructors from './pages/Instructors'
import Login from './pages/Login'
import Requests from './pages/Requests'
import Rooms from './pages/Rooms'
import Timetable from './pages/Timetable'
import Users from './pages/Users'
import './App.css'

const COORDINATOR: NavItem[] = [
  { to: '/', label: 'Dashboard', end: true },
  { to: '/timetable', label: 'Timetable' },
  { to: '/courses', label: 'Courses' },
  { to: '/instructors', label: 'Instructors' },
  { to: '/rooms', label: 'Rooms' },
  { to: '/constraints', label: 'Constraints' },
  { to: '/requests', label: 'Requests' },
  { to: '/users', label: 'Users' },
]

const INSTRUCTOR: NavItem[] = [
  { to: '/', label: 'My courses', end: true },
  { to: '/availability', label: 'Availability' },
  { to: '/timetable', label: 'Timetable' },
  { to: '/profile', label: 'Profile' },
]

const notFound = <Route path="*" element={<div className="state">Page not found.</div>} />

function Screens() {
  const { session, me, error, loading, reload } = useAuth()

  if (!supabase) {
    return (
      <Notice title="Sign-in is not set up">
        Add <code>VITE_SUPABASE_URL</code> and <code>VITE_SUPABASE_KEY</code> (the
        project's publishable key) to <code>.env</code>, then restart <code>npm run dev</code>.
      </Notice>
    )
  }
  if (session === undefined) return <Spinner />
  if (!session) return <Login />
  if (!me) {
    if (loading || !error) return <Spinner />
    return (
      <Notice title="Could not load your account">
        <ErrorBox error={error} onRetry={reload} />
      </Notice>
    )
  }

  if (me.role === 'coordinator') {
    return (
      <Routes>
        <Route element={<Layout nav={COORDINATOR} />}>
          <Route index element={<Dashboard />} />
          <Route path="timetable" element={<Timetable />} />
          <Route path="courses" element={<Courses />} />
          <Route path="instructors" element={<Instructors />} />
          <Route path="rooms" element={<Rooms />} />
          <Route path="constraints" element={<Constraints />} />
          <Route path="requests" element={<Requests />} />
          <Route path="users" element={<Users />} />
          {notFound}
        </Route>
      </Routes>
    )
  }
  if (me.claim) {
    return (
      <Notice title="Waiting for a coordinator">
        There is already an instructor record for <b>{me.claim.name}</b> with your email. An
        academic coordinator has to confirm that this account is yours before you can
        continue.
        <p><button className="btn btn-sm" onClick={reload}>Check again</button></p>
      </Notice>
    )
  }
  return (
    <Routes>
      <Route element={<Layout nav={INSTRUCTOR} />}>
        <Route index element={<MyCourses />} />
        <Route path="availability" element={<Availability />} />
        <Route path="timetable" element={<Timetable />} />
        <Route path="profile" element={<Profile />} />
        {notFound}
      </Route>
    </Routes>
  )
}

function Notice({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="auth">
      <div className="auth-card">
        <img className="auth-mascot" src="/chronos-mascot.svg" alt="" />
        <h1>{title}</h1>
        <div>{children}</div>
        {supabase && <button className="link-btn" onClick={signOut}>Sign out</button>}
      </div>
    </div>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider><Screens /></AuthProvider>
    </BrowserRouter>
  )
}
