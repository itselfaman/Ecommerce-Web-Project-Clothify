import { useState } from 'react'
import { api, money } from '../lib/api'
export const emptyAddress = { name: '', phone: '', line1: '', line2: '', city: '', state: '', pincode: '', label: 'Home', is_default: false }
export function DeliveryCheck({ subtotal = 0 }) {
  const [pin, setPin] = useState('')
  const [quote, setQuote] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function check(e) {
    e.preventDefault(); setError(''); setQuote(null); setBusy(true)
    try { setQuote(await api(`/delivery/${pin}?subtotal_paise=${subtotal}`)) } catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  return <section className="delivery-check"><h2>Delivery options</h2><form className="delivery-input" onSubmit={check}><input aria-label="Delivery PIN code" inputMode="numeric" pattern="[1-9][0-9]{5}" maxLength={6} required placeholder="Enter PIN code" value={pin} onChange={e => { setPin(e.target.value); setQuote(null) }} /><button disabled={busy}>{busy ? 'Checking…' : 'CHECK'}</button></form>{error && <p className="error" role="alert">{error}</p>}{quote && <div role="status"><p><strong>{quote.district}, {quote.state}</strong></p>{quote.serviceable ? <><p>Estimated delivery: {quote.earliest_date} – {quote.latest_date}</p><p>Shipping: {quote.shipping_paise ? money(quote.shipping_paise) : 'Free'}</p></> : <p>This PIN is outside our configured service area.</p>}<p className="price-note">{quote.note}</p></div>}</section>
}
export function AddressForm({ initial = emptyAddress, addressId, onSaved, onCancel, disabled = false }) {
  const [form, setForm] = useState({ ...emptyAddress, ...initial })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [postal, setPostal] = useState(null)
  const [checking, setChecking] = useState(false)
  async function lookup() {
    setChecking(true); setError('')
    try {
      const quote = await api(`/delivery/${form.pincode}`)
      setPostal(quote)
      setForm(current => ({ ...current, state: quote.state, city: current.city || quote.district }))
    } catch (e) { setError(e.message) } finally { setChecking(false) }
  }
  async function save(e) {
    e.preventDefault(); setBusy(true); setError('')
    try { const saved = await api(addressId ? `/addresses/${addressId}` : '/addresses', { method: addressId ? 'PUT' : 'POST', body: form }); await onSaved(saved) }
    catch (e) { setError(e.message) } finally { setBusy(false) }
  }
  const field = (key, label, attributes = {}) => <label>{label}<input required={key !== 'line2'} value={form[key]} onChange={e => { setForm({ ...form, [key]: e.target.value }); if (key === 'pincode') setPostal(null) }} disabled={disabled || busy} {...attributes} /></label>
  return <form className="address-form panel" onSubmit={save}><h2>{addressId ? 'Edit address' : 'Add delivery address'}</h2><div className="form-two-columns">{field('name','Full name',{minLength:2,maxLength:100,autoComplete:'name'})}{field('phone','Mobile number',{pattern:'[6-9][0-9]{9}',maxLength:10,inputMode:'tel',autoComplete:'tel-national'})}</div>{field('line1','House / flat / street',{minLength:5,maxLength:200,autoComplete:'address-line1'})}{field('line2','Area / landmark (optional)',{maxLength:200,autoComplete:'address-line2'})}<div className="delivery-input">{field('pincode','PIN code',{pattern:'[1-9][0-9]{5}',maxLength:6,inputMode:'numeric',autoComplete:'postal-code'})}<button type="button" disabled={checking || !/^[1-9]\d{5}$/.test(form.pincode)} onClick={lookup}>{checking ? 'Checking…' : 'Check PIN'}</button></div>{postal && <p className="price-note">Postal directory: {postal.district}, {postal.state}. {postal.serviceable ? 'Within the configured service area.' : 'Outside the configured service area.'}</p>}<div className="form-two-columns">{field('city','City / district',{minLength:2,maxLength:100,autoComplete:'address-level2'})}{field('state','State',{minLength:2,maxLength:100,autoComplete:'address-level1',placeholder:'Filled by Check PIN',readOnly:true})}</div><label>Address label<select value={form.label} onChange={e => setForm({ ...form, label: e.target.value })}><option>Home</option><option>Work</option><option>Other</option></select></label><label className="checkbox"><input type="checkbox" checked={form.is_default} onChange={e => setForm({ ...form, is_default: e.target.checked })} />Make this my default address</label>{error && <p className="error" role="alert">{error}</p>}<div className="actions"><button className="primary" disabled={busy || disabled || checking}>{busy ? 'Saving…' : 'SAVE ADDRESS'}</button>{onCancel && <button type="button" disabled={busy} onClick={onCancel}>Cancel</button>}</div></form>
}
