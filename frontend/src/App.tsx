import { lazy, Suspense, type ReactNode } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { AppLayout } from '@/layouts/AppLayout'
import { useAuth } from '@/hooks/useAuth'
import { Spinner } from '@/components/ui'

const Landing = lazy(() => import('@/pages/Landing'))
const Login = lazy(() => import('@/pages/Auth').then((m) => ({ default: m.Login })))
const Register = lazy(() => import('@/pages/Auth').then((m) => ({ default: m.Register })))
const Dashboard = lazy(() => import('@/pages/Dashboard'))
const Profile = lazy(() => import('@/pages/Profile'))
const Courses = lazy(() => import('@/pages/Courses'))
const CourseDetail = lazy(() => import('@/pages/CourseDetail'))
const SearchPage = lazy(() => import('@/pages/Search'))
const Recommendations = lazy(() => import('@/pages/Recommendations'))
const Saved = lazy(() => import('@/pages/Saved'))
const History = lazy(() => import('@/pages/History'))
const Insights = lazy(() => import('@/pages/Insights'))
const Admin = lazy(() => import('@/pages/Admin'))
const NotFound = lazy(() => import('@/pages/NotFound'))

function RequireAuth({ children, admin }: { children: ReactNode; admin?: boolean }) {
  const { user, loading } = useAuth()
  const loc = useLocation()
  if (loading) return <Spinner label="Đang xác thực…" className="min-h-screen" />
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname + loc.search }} />
  if (admin && user.role !== 'admin') return <Navigate to="/dashboard" replace />
  return <>{children}</>
}

/** Trang khóa học xem được khi chưa đăng nhập (layout công khai) hoặc trong ứng dụng. */
function MaybeApp({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <Spinner className="min-h-screen" />
  return user ? <>{children}</> : <Navigate to="/login" replace />
}

export default function App() {
  return (
    <Suspense fallback={<Spinner className="min-h-screen" />}>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route element={<RequireAuth><AppLayout /></RequireAuth>}>
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/profile" element={<Profile />} />
          <Route path="/recommendations" element={<Recommendations />} />
          <Route path="/search" element={<SearchPage />} />
          <Route path="/saved" element={<Saved />} />
          <Route path="/history" element={<History />} />
          <Route path="/insights" element={<Insights />} />
          <Route path="/admin" element={<RequireAuth admin><Admin /></RequireAuth>} />
          <Route path="/courses" element={<MaybeApp><Courses /></MaybeApp>} />
          <Route path="/courses/:id" element={<MaybeApp><CourseDetail /></MaybeApp>} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Routes>
    </Suspense>
  )
}
