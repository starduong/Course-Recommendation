import { lazy, Suspense, type ReactNode } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { AppLayout } from '@/layouts/AppLayout'
import { useAuth } from '@/hooks/useAuth'
import { Spinner } from '@/components/ui'

const Landing = lazy(() => import('@/pages/Landing'))
const Login = lazy(() => import('@/pages/Auth').then((m) => ({ default: m.Login })))
const Register = lazy(() => import('@/pages/Auth').then((m) => ({ default: m.Register })))
const Profile = lazy(() => import('@/pages/Profile'))
const Courses = lazy(() => import('@/pages/Courses'))
const CourseDetail = lazy(() => import('@/pages/CourseDetail'))
const Recommendations = lazy(() => import('@/pages/Recommendations'))
const History = lazy(() => import('@/pages/History'))
const Insights = lazy(() => import('@/pages/Insights'))
const Admin = lazy(() => import('@/pages/Admin'))
const NotFound = lazy(() => import('@/pages/NotFound'))

function RequireAuth({ children, admin }: { children: ReactNode; admin?: boolean }) {
  const { user, loading } = useAuth()
  const loc = useLocation()
  if (loading) return <Spinner label="Đang xác thực…" className="min-h-screen" />
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname + loc.search }} />
  if (admin && user.role !== 'admin') return <Navigate to="/recommendations" replace />
  // Tài khoản admin chỉ dùng trang Admin.
  if (!admin && user.role === 'admin' && loc.pathname !== '/admin') return <Navigate to="/admin" replace />
  return <>{children}</>
}

/** Trang khóa học xem được khi chưa đăng nhập (layout công khai) hoặc trong ứng dụng. */
function MaybeApp({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <Spinner className="min-h-screen" />
  if (!user) return <Navigate to="/login" replace />
  if (user.role === 'admin') return <Navigate to="/admin" replace />
  return <>{children}</>
}

export default function App() {
  return (
    <Suspense fallback={<Spinner className="min-h-screen" />}>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route element={<RequireAuth><AppLayout /></RequireAuth>}>
          <Route path="/dashboard" element={<Navigate to="/recommendations" replace />} />
          <Route path="/profile" element={<Profile />} />
          <Route path="/recommendations" element={<Recommendations />} />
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
