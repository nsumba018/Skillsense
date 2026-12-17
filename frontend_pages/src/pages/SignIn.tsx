import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { AtSign, Lock, Eye, EyeOff, ArrowRight, Loader2, AlertCircle } from 'lucide-react'
import { useAuth } from '../auth/AuthContext'
import { ApiError } from '../services/http'

const DEMO_ACCOUNTS = [
  { role: 'Labour Market Analyst', email: 'analyst@skillsense.rw', password: 'analyst123' },
  { role: 'Education Planner', email: 'planner@skillsense.rw', password: 'planner123' },
  { role: 'Career Advisor', email: 'advisor@skillsense.rw', password: 'advisor123' },
] as const

export default function SignIn() {
  const { user, loading, login } = useAuth()
  const navigate = useNavigate()
  const from = '/dashboard'

  const [showPassword, setShowPassword] = useState(false)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [remember, setRemember] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  function fillCredentials(demo: typeof DEMO_ACCOUNTS[number]) {
    setEmail(demo.email)
    setPassword(demo.password)
    setError(null)
  }

  if (!loading && user && !submitting) return <Navigate to={user.must_change_password ? '/set-password' : from} replace />

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      const me = await login(email.trim(), password, remember)
      if (me.must_change_password) {
        navigate('/set-password', { replace: true, state: { oneTimePassword: password } })
      } else {
        navigate(from, { replace: true })
      }
    } catch (err) {
      // Only reset on failure: on success the page is navigating away, and clearing `submitting` first would let the
      // "already signed in" redirect above win the race and drop the one-time password passed to /set-password.
      setSubmitting(false)
      setError(
        err instanceof ApiError && err.status === 401
          ? 'Incorrect email or password.'
          : err instanceof ApiError
            ? err.message
            : 'Sign-in failed. Please try again.',
      )
    }
  }

  return (
    <div className="flex h-screen flex-col lg:flex-row">
      {/* Left brand panel */}
      <aside className="relative flex flex-col overflow-hidden bg-gradient-to-br from-[#12277B] via-[#0E1F63] to-[#0B1A54] px-10 py-12 text-white lg:w-1/2 lg:px-16 lg:py-14">
        <div
          className="pointer-events-none absolute inset-0 opacity-[0.18]"
          style={{
            backgroundImage: 'radial-gradient(rgba(255,255,255,0.9) 1px, transparent 1.4px)',
            backgroundSize: '15px 15px',
            WebkitMaskImage: 'radial-gradient(circle at 70% 42%, black 0%, black 34%, transparent 60%)',
            maskImage: 'radial-gradient(circle at 70% 42%, black 0%, black 34%, transparent 60%)',
          }}
        />
        <div className="pointer-events-none absolute right-[-6%] top-[18%] h-[520px] w-[520px] rounded-full border border-white/10 opacity-40" />

        <Link to="/" className="relative flex w-fit items-center gap-3">
          <img src="/logo_icon.webp" alt="SkillSense logo" className="h-9 w-auto" />
          <span className="text-xl font-bold tracking-tight text-white">SkillSense</span>
        </Link>

        <div className="relative mt-8 max-w-lg lg:mt-10">
          <h1 className="text-[42px] font-extrabold leading-[1.08] tracking-tight lg:text-[56px]">
            Predictive Intelligence for Rwanda's <span className="text-[#5EEAD4]">Workforce.</span>
          </h1>
          <p className="mt-6 max-w-md text-base leading-relaxed text-blue-100/75">
            Forecast which roles employers will need across 9 sectors over the next 6 months, 1 year and 2 years —
            built on 22+ years of labour data and 919 real job postings.
          </p>

          <div className="mt-6 flex gap-10">
            <div>
              <div className="text-4xl font-extrabold text-white">9</div>
              <div className="mt-2 text-xs font-semibold uppercase tracking-wider text-blue-200/50">
                Economic
                <br />
                sectors
              </div>
            </div>
            <div>
              <div className="text-4xl font-extrabold text-white">919</div>
              <div className="mt-2 text-xs font-semibold uppercase tracking-wider text-blue-200/50">
                Job postings
                <br />
                analysed
              </div>
            </div>
            <div>
              <div className="text-4xl font-extrabold text-white">0.99</div>
              <div className="mt-2 text-xs font-semibold uppercase tracking-wider text-blue-200/50">
                Rank
                <br />
                correlation
              </div>
            </div>
          </div>
        </div>

        <p className="relative mt-auto pt-6 text-sm text-blue-200/40">
          © 2026 SkillSense: Workforce Intelligence for Rwanda
        </p>
      </aside>

      {/* Right form panel */}
      <main className="flex flex-1 items-center justify-center bg-page px-6 py-12 lg:px-16">
        <div className="w-full max-w-md">
          <h2 className="text-4xl font-extrabold leading-tight tracking-tight text-navy">Sign in to SkillSense</h2>
          <p className="mt-4 text-lg text-gray-500">Enter your account credentials to continue.</p>

          <form className="mt-10 space-y-6" onSubmit={onSubmit} noValidate>
            {error && (
              <div
                role="alert"
                data-testid="signin-error"
                className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-700"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                {error}
              </div>
            )}

            <div>
              <label htmlFor="email" className="mb-2 block text-sm font-bold text-gray-900">
                Email
              </label>
              <div className="flex items-center overflow-hidden rounded-lg border border-gray-300 bg-white transition-colors focus-within:border-primary focus-within:ring-2 focus-within:ring-primary/20">
                <span className="flex items-center self-stretch border-r border-gray-200 px-3.5 text-gray-400">
                  <AtSign className="h-5 w-5" />
                </span>
                <input
                  id="email"
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@organization.rw"
                  className="w-full bg-transparent px-4 py-3 text-[15px] text-gray-900 placeholder-gray-400 outline-none"
                />
              </div>
            </div>

            <div>
              <label htmlFor="password" className="mb-2 block text-sm font-bold text-gray-900">
                Password
              </label>
              <div className="flex items-center overflow-hidden rounded-lg border border-gray-300 bg-white transition-colors focus-within:border-primary focus-within:ring-2 focus-within:ring-primary/20">
                <span className="flex items-center self-stretch border-r border-gray-200 px-3.5 text-gray-400">
                  <Lock className="h-5 w-5" />
                </span>
                <input
                  id="password"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••••••"
                  className="w-full bg-transparent px-4 py-3 text-[15px] text-gray-900 placeholder-gray-400 outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  className="px-3.5 text-gray-400 hover:text-gray-600"
                >
                  {showPassword ? <EyeOff className="h-5 w-5" /> : <Eye className="h-5 w-5" />}
                </button>
              </div>
            </div>

            <div className="flex items-center justify-between">
              <label className="flex items-center gap-2 text-[15px] text-gray-700">
                <input
                  type="checkbox"
                  checked={remember}
                  onChange={(e) => setRemember(e.target.checked)}
                  className="h-5 w-5 rounded border-gray-300 text-primary focus:ring-primary/30"
                />
                Remember me
              </label>
              <Link to="/forgot-password" className="text-[15px] font-bold text-primary hover:underline">
                Forgot Password?
              </Link>
            </div>

            <button
              type="submit"
              disabled={submitting || !email || !password}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-navy py-4 text-base font-bold text-white shadow-sm transition-colors hover:bg-dark-navy disabled:cursor-not-allowed disabled:opacity-60"
            >
              {submitting ? <Loader2 className="h-5 w-5 animate-spin" /> : null}
              {submitting ? 'Signing in…' : 'Sign In'}
              {!submitting && <ArrowRight className="h-5 w-5" />}
            </button>
          </form>

          {/* Demo credentials */}
          <div className="mt-5 rounded-lg border border-blue-200 bg-blue-50/70 px-3 py-2.5">
            <p className="mb-2 text-[10px] font-bold uppercase tracking-wider text-blue-700">Demo accounts</p>
            <div className="space-y-1.5">
              {DEMO_ACCOUNTS.map((d) => (
                <button
                  key={d.role}
                  type="button"
                  onClick={() => fillCredentials(d)}
                  className={`flex w-full items-center justify-between rounded-md border px-2.5 py-1.5 text-left text-xs transition-colors ${
                    email === d.email
                      ? 'border-blue-400 bg-blue-100 text-blue-900'
                      : 'border-blue-200 bg-white text-gray-700 hover:border-blue-300 hover:bg-blue-50'
                  }`}
                >
                  <span className="font-semibold">{d.role}</span>
                  <span className="text-[11px] text-gray-400">{d.email}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      </main>
    </div>
  )
}
