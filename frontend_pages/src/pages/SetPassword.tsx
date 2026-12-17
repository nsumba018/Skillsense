import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { ArrowRight, Loader2, AlertCircle, ShieldCheck } from 'lucide-react'
import { authApi } from '../services/api'
import { ApiError, tokenStore } from '../services/http'
import { useAuth, ROLE_LABELS } from '../auth/AuthContext'

const inputClass =
  'w-full rounded-lg border border-gray-300 bg-white px-4 py-3 text-[15px] text-gray-900 placeholder-gray-400 outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20'

/**
 * First sign-in of an invited user: they signed in with the emailed one-time password and must now choose their own.
 * Every dashboard page sends them here until they do (auth/ProtectedRoute.tsx); the API enforces the same rule.
 */
export default function SetPassword() {
  const { user, loading, setUser, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  // The sign-in page passes the one-time password along, so the user doesn't have to type it twice.
  const passedPassword = (location.state as { oneTimePassword?: string } | null)?.oneTimePassword ?? ''

  const [oneTime, setOneTime] = useState(passedPassword)
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (loading) return null
  if (!user) return <Navigate to="/signin" replace />
  if (!user.must_change_password) return <Navigate to="/dashboard" replace />

  const mismatch = confirm.length > 0 && password !== confirm
  const canSubmit = oneTime && password.length >= 8 && confirm && !mismatch

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    setSubmitting(true)
    try {
      await authApi.changePassword(oneTime, password, tokenStore.refresh)
      setUser(await authApi.me())
      navigate('/dashboard', { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not set your password. Please try again.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="flex h-screen flex-col lg:flex-row">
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
            Welcome to <span className="text-[#5EEAD4]">SkillSense.</span>
          </h1>
          <p className="mt-6 max-w-md text-base leading-relaxed text-blue-100/75">
            You signed in with a one-time password. Choose your own password below to activate your account.
          </p>
        </div>

        <div className="relative mt-auto pt-6">
          <div className="flex items-start gap-4 rounded-xl border border-white/10 bg-white/10 p-5 backdrop-blur-sm">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-accent/20">
              <ShieldCheck className="h-6 w-6 text-accent" strokeWidth={2} />
            </div>
            <div>
              <h4 className="text-base font-bold text-white">Private to you</h4>
              <p className="mt-1 text-sm leading-relaxed text-blue-100/70">
                The emailed password stops working once you choose your own. No one else, including your administrator, will know the new one.
              </p>
            </div>
          </div>
          <p className="mt-6 text-sm text-blue-200/40">
            © 2026 SkillSense: Workforce Intelligence for Rwanda
          </p>
        </div>
      </aside>

      <main className="flex flex-1 items-center justify-center bg-page px-6 py-12 lg:px-16">
        <div className="w-full max-w-md">
          <h2 className="text-3xl font-extrabold tracking-tight text-navy">
            Hello, {user.first_name || user.email}!
          </h2>
          <p className="mt-3 text-base text-gray-500">
            You've been invited as{' '}
            <span className="font-bold text-gray-700">{ROLE_LABELS[user.role] ?? user.role}</span>
            {user.institution ? ` at ${user.institution.name}` : ''}. Choose your password to get started.
          </p>

          <form className="mt-10 space-y-6" onSubmit={onSubmit} noValidate>
            {error && (
              <div
                role="alert"
                data-testid="set-password-error"
                className="flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-700"
              >
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                {error}
              </div>
            )}

            <div>
              <label htmlFor="email-display" className="mb-2 block text-sm font-bold text-gray-900">
                Your SkillSense sign-in email
              </label>
              <input
                id="email-display"
                type="email"
                value={user.email}
                disabled
                className="w-full rounded-lg border border-gray-200 bg-gray-50 px-4 py-3 text-[15px] text-gray-500"
              />
              <p className="mt-2 text-xs text-gray-500">Use this email every time you sign in.</p>
            </div>

            {!passedPassword && (
              <div>
                <label htmlFor="oneTimePassword" className="mb-2 block text-sm font-bold text-gray-900">
                  One-time password (from your invitation email)
                </label>
                <input
                  id="oneTimePassword"
                  type="password"
                  autoComplete="current-password"
                  value={oneTime}
                  onChange={(e) => setOneTime(e.target.value)}
                  className={inputClass}
                />
              </div>
            )}

            <div>
              <label htmlFor="password" className="mb-2 block text-sm font-bold text-gray-900">
                Create your password
              </label>
              <input
                id="password"
                type="password"
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="At least 8 characters"
                className={inputClass}
              />
            </div>

            <div>
              <label htmlFor="confirmPassword" className="mb-2 block text-sm font-bold text-gray-900">
                Confirm password
              </label>
              <input
                id="confirmPassword"
                type="password"
                autoComplete="new-password"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                placeholder="Re-enter your password"
                className={`${inputClass} ${mismatch ? 'border-red-400' : ''}`}
              />
              {mismatch && <p className="mt-2 text-xs font-medium text-red-600">Passwords do not match.</p>}
            </div>

            <button
              type="submit"
              disabled={!canSubmit || submitting}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-navy py-4 text-base font-bold text-white shadow-sm transition-colors hover:bg-dark-navy disabled:cursor-not-allowed disabled:opacity-60"
            >
              {submitting ? <Loader2 className="h-5 w-5 animate-spin" /> : null}
              {submitting ? 'Activating account…' : 'Set password & continue'}
              {!submitting && <ArrowRight className="h-5 w-5" />}
            </button>
            <button
              type="button"
              onClick={() => logout()}
              className="w-full text-center text-sm font-bold text-gray-500 hover:text-navy"
            >
              Sign out
            </button>
          </form>
        </div>
      </main>
    </div>
  )
}
