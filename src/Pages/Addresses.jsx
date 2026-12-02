import { useEffect, useState } from 'react'
import AccountGate from '../Components/AccountGate'
import { AddressForm } from '../Components/AddressForm'
import { api } from '../lib/api'
export default function Addresses() { return <AccountGate><AddressBook /></AccountGate> }
function AddressBook() {
  const [items, setItems] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [editing, setEditing] = useState(null)
  const [adding, setAdding] = useState(false)
  const [busy, setBusy] = useState(false)
  async function load() {
    setError(''); setLoading(true)
    try { setItems(await api('/addresses')) } catch(e) { setError(e.message) } finally { setLoading(false) }
  }
  useEffect(() => { load() }, [])
  async function action(fn) {
    setBusy(true); setError('')
    try { await fn(); await load() } catch(e) { setError(e.message) } finally { setBusy(false) }
  }
  return <div className="page"><div className="section-heading"><h1>Saved addresses</h1><button className="outline-primary" onClick={() => { setAdding(true); setEditing(null) }}>ADD NEW ADDRESS</button></div>{error && <p className="error" role="alert">{error}</p>}{adding && <AddressForm key={editing?.id || 'new'} initial={editing || undefined} addressId={editing?.id} onCancel={() => setAdding(false)} onSaved={async () => { await load(); setAdding(false); setEditing(null) }} />}{loading ? <p>Loading addresses…</p> : <div className="address-grid">{items.map(a => <article className="address-card panel" key={a.id}><div className="section-heading"><h2>{a.name}</h2><span className="badge">{a.is_default ? 'Default' : a.label}</span></div><p>{a.line1}, {a.line2 && `${a.line2}, `}{a.city}, {a.state} – {a.pincode}</p><p>Mobile: {a.phone}</p><div className="actions"><button disabled={busy} onClick={() => { setEditing(a); setAdding(true) }}>Edit</button>{!a.is_default && <button disabled={busy} onClick={() => action(() => api(`/addresses/${a.id}`, { method:'PUT', body:{...a,is_default:true} }))}>Set default</button>}<button disabled={busy} onClick={() => action(() => api(`/addresses/${a.id}`, {method:'DELETE'}))}>Remove</button></div></article>)}</div>}{!loading && !items.length && !adding && <div className="empty">Save your first delivery address to make checkout quicker.</div>}</div>
}
