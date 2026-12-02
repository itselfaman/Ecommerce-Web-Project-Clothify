import { useContext } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { ShopContext } from '../Context/ShopContext'
export default function AccountGate({ children, admin = false }) {
  const { user, authLoading, authError } = useContext(ShopContext)
  if (authLoading) return <div className="page">Loading your account…</div>
  if (authError) return <div className="page"><p role="alert">{authError}</p><button onClick={() => location.reload()}>Retry</button></div>
  if (!user) return <div className="page empty"><h1>Sign in to continue</h1><p>Your cart, saved items and orders stay with your account.</p><Link className="primary" to="/login">Sign in with email</Link></div>
  if (admin && user.role !== 'admin') return <Navigate to="/" replace />
  return children
}
