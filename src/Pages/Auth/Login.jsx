import { useContext, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { ShopContext } from '../../Context/ShopContext'
import { api } from '../../lib/api'

export default function Login() {
  const { signIn } = useContext(ShopContext)
  const navigate = useNavigate()
  const location = useLocation()
  const [mode, setMode] = useState(location.pathname === '/signup' ? 'register' : 'login')
  const [email, setEmail] = useState('')
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [otp, setOtp] = useState('')
  const [sent, setSent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [delivery, setDelivery] = useState('')
  const verifying = mode !== 'login'
  function changeMode(next) {
    setMode(next); setSent(false); setOtp(''); setPassword(''); setConfirmPassword(''); setError(''); setMessage('')
  }
  async function requestCode() {
    setBusy(true); setError(''); setMessage('')
    try {
      const data = await api('/auth/request-otp', { method: 'POST', body: { email } })
      setSent(true); setMessage(data.message); setDelivery(data.delivery || '')
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  async function submit(e) {
    e.preventDefault()
    if (verifying && !sent) return requestCode()
    if (verifying && password !== confirmPassword) { setError('Passwords do not match.'); return }
    setBusy(true); setError('')
    try {
      const user = await signIn(verifying ? { email, otp, name, password } : { email, password })
      setPassword(''); setConfirmPassword('')
      navigate(user.role === 'admin' ? '/admin' : '/shop')
    } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  return <div className="page"><form onSubmit={submit} className="auth-card panel">
    <p className="eyebrow">YOUR CLOTHIFY ACCOUNT</p>
    <h1>{mode === 'login' ? 'Welcome back' : mode === 'register' ? 'Create your account' : 'Set or reset password'}</h1>
    <p>{mode === 'login' ? 'Sign in with your verified email and password.' : mode === 'register' ? 'Verify your email with an OTP, then create a password for future sign-ins.' : 'Verify your email with an OTP to securely set a new password. Existing sessions will be signed out.'}</p>
    <label>Email address<input type="email" autoComplete="email" required value={email} disabled={sent || busy} onChange={e => setEmail(e.target.value)} /></label>
    {mode === 'register' && !sent && <label>Name (optional)<input maxLength={100} autoComplete="name" value={name} disabled={busy} onChange={e => setName(e.target.value)} /></label>}
    {sent && <label>6-digit email code<input autoComplete="one-time-code" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} required value={otp} disabled={busy} onChange={e => setOtp(e.target.value)} /></label>}
    {(!verifying || sent) && <label>{verifying ? 'New password' : 'Password'}<input type="password" autoComplete={verifying ? 'new-password' : 'current-password'} minLength={verifying ? 12 : 1} maxLength={128} required value={password} disabled={busy} onChange={e => setPassword(e.target.value)} /></label>}
    {verifying && sent && <><p className="muted">Use 12 to 128 characters. You can use a long passphrase.</p><label>Confirm password<input type="password" autoComplete="new-password" minLength={12} maxLength={128} required value={confirmPassword} disabled={busy} onChange={e => setConfirmPassword(e.target.value)} /></label></>}
    {message && <p role="status">{message}</p>}{error && <p className="error" role="alert">{error}</p>}
    {sent && delivery === 'local' && <p><a href="http://localhost:8025" target="_blank" rel="noopener noreferrer">Open local OTP inbox</a></p>}
    <button className="primary" disabled={busy}>{busy ? 'Please wait...' : !verifying ? 'Sign in' : !sent ? 'Send email OTP' : mode === 'register' ? 'Verify email and create account' : 'Verify and save password'}</button>
    {sent && <div className="actions"><button type="button" disabled={busy} onClick={requestCode}>Resend code</button><button type="button" disabled={busy} onClick={() => { setSent(false); setOtp(''); setPassword(''); setConfirmPassword(''); setMessage(''); setError('') }}>Change email</button></div>}
    <div className="actions">
      {mode !== 'login' && <button type="button" disabled={busy} onClick={() => changeMode('login')}>Back to sign in</button>}
      {mode === 'login' && <><button type="button" disabled={busy} onClick={() => changeMode('register')}>Create account</button><button type="button" disabled={busy} onClick={() => changeMode('reset')}>Forgot password / Set password</button></>}
    </div>
    <Link to="/shop">Continue browsing</Link>
  </form></div>
}
