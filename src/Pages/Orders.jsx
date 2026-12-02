import { useContext, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import AccountGate from '../Components/AccountGate'
import Dialog from '../Components/Dialog'
import { ShopContext } from '../Context/ShopContext'
import { api, money } from '../lib/api'
import { payForOrder } from '../lib/payments'
export const statusLabel=value=>value.replaceAll('_',' ')
function OrderList(){
  const {refreshAccount}=useContext(ShopContext)
  const [orders,setOrders]=useState([])
  const [loading,setLoading]=useState(true)
  const [error,setError]=useState('')
  const [busy,setBusy]=useState('')
  const [request,setRequest]=useState(null)
  const [reason,setReason]=useState('')
  async function load(){setLoading(true);try{setOrders(await api('/orders'))}catch(e){setError(e.message)}finally{setLoading(false)}}
  useEffect(()=>{load()},[])
  async function pay(order){setBusy(order.id);setError('');try{await payForOrder(order.id);await refreshAccount();await load()}catch(e){setError(e.message)}finally{setBusy('')}}
  async function submit(e){e.preventDefault();setBusy(request.orderId);setError('');try{await api(`/orders/${request.orderId}/requests`,{method:'POST',body:{kind:request.kind,reason}});setRequest(null);setReason('');await load()}catch(e){setError(e.message)}finally{setBusy('')}}
  function startRequest(orderId,kind){setReason('');setError('');setRequest({orderId,kind})}
  const trail=['pending_payment','confirmed','shipped','delivered']
  return <div className="page"><div className="section-heading"><div><p className="eyebrow">YOUR CLOTHIFY JOURNEY</p><h1>My orders</h1></div><button disabled={!!busy} onClick={()=>{setError('');load()}}>REFRESH STATUS</button></div>{error&&!request&&<p className="error" role="alert">{error}</p>}{loading?<p>Loading orders…</p>:!orders.length?<div className="empty"><p>No orders yet.</p><Link className="primary" to="/shop">EXPLORE THE COLLECTION</Link></div>:orders.map(o=>{
    const cancellation=o.requests.find(r=>r.kind==='cancellation')
    const returned=o.requests.find(r=>r.kind==='return')
    const canReturn=o.status==='delivered'&&o.delivered_at&&Date.now()<=new Date(o.delivered_at).getTime()+o.return_window_days*86400000
    const stage=trail.indexOf(o.status==='returned'?'delivered':o.status)
    return <article className="panel order" key={o.id}><div className="section-heading"><div><h2>Order {o.id.slice(0,8)}</h2>{o.is_demo&&<span className="demo-badge">Demo order — no physical shipment</span>}<p className="price-note">{new Date(o.created_at).toLocaleString('en-IN')}</p></div><div><strong>{money(o.amount_paise)}</strong><p className={`order-status status-${o.status}`}>{statusLabel(o.status)}</p></div></div>{o.status!=='cancelled'&&<ol className="order-progress">{trail.map((s,i)=><li className={i<=stage?'reached':''} key={s}>{statusLabel(s)}</li>)}</ol>}{o.items.map(i=><div className="order-item" key={i.id}><Link to={`/product/${i.product_id}`}><img src={i.image} alt={i.name}/></Link><div><strong>{i.name}</strong><p className="variant-label">{i.size} / {i.color} · Qty {i.quantity}</p>{o.status==='delivered'&&<Link className="text-link" to={`/product/${i.product_id}`}>Write a verified review</Link>}</div><strong>{money(i.price_paise*i.quantity)}</strong></div>)}<div className="order-information"><p><strong>Deliver to:</strong> {o.address}</p><p>Items: {money(o.subtotal_paise)} · Shipping: {o.shipping_paise?money(o.shipping_paise):'Free'}</p>{o.delivery_window?.earliest_date&&<p>Estimated window: {o.delivery_window.earliest_date} – {o.delivery_window.latest_date} {o.is_demo?'(demo estimate)':''}</p>}{o.tracking_number&&<p><strong>Tracking number:</strong> {o.tracking_number}</p>}{o.delivered_at&&<p>Delivered: {new Date(o.delivered_at).toLocaleDateString('en-IN')} · Return window: {o.return_window_days} days.</p>}</div><div className="actions">{o.status==='pending_payment'&&(!cancellation||cancellation.status==='rejected')&&<button className="primary" disabled={!!busy} onClick={()=>pay(o)}>{busy===o.id?'PROCESSING…':'COMPLETE PAYMENT'}</button>}{['pending_payment','confirmed'].includes(o.status)&&!cancellation&&<button disabled={!!busy} onClick={()=>startRequest(o.id,'cancellation')}>Request cancellation</button>}{canReturn&&!returned&&<button disabled={!!busy} onClick={()=>startRequest(o.id,'return')}>Request return</button>}</div>{o.requests.map(r=><div className="order-request-status" key={r.id}><strong>{statusLabel(r.kind)}: {statusLabel(r.status)}</strong><p>{r.reason}</p>{r.admin_note&&<p>Store response: {r.admin_note}</p>}<p>Refund: {statusLabel(r.refund_status)}{r.refund_id?` · ${r.refund_id}`:''}</p>{r.refund_status==='pending'&&<p className="price-note">The payment provider has not yet confirmed completion. Refund status will be reconciled by the store.</p>}</div>)}</article>
  })}<Dialog open={!!request} onClose={()=>{if(!busy)setRequest(null)}} title={`Request ${request?.kind||''}`}><form className="request-form" onSubmit={submit}><p>Requests apply to the full order. The store reviews each request before cancellation or return processing.</p><label>Tell us the reason<textarea required minLength={10} maxLength={1000} value={reason} onChange={e=>setReason(e.target.value)}/></label>{error&&<p className="error" role="alert">{error}</p>}<button className="primary" disabled={!!busy}>{busy?'SENDING…':'SUBMIT REQUEST'}</button></form></Dialog></div>
}
export default function Orders(){return <AccountGate><OrderList/></AccountGate>}
