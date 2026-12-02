import { useContext, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ShopContext } from '../Context/ShopContext'
import { api, assetUrl } from '../lib/api'
export default function Reviews({ productId }) {
  const { user } = useContext(ShopContext)
  const [data,setData] = useState({items:[],total:0})
  const [eligibility,setEligibility] = useState({eligible:false,already_reviewed:false})
  const [error,setError] = useState('')
  const [message,setMessage] = useState('')
  const [loading,setLoading] = useState(true)
  const [busy,setBusy] = useState(false)
  const [files,setFiles] = useState([])
  const [form,setForm] = useState({rating:5,title:'',body:''})
  const [page,setPage] = useState(1)
  async function load() {
    setLoading(true)
    try { setData(await api(`/products/${productId}/reviews?page=${page}`)); if(user) setEligibility(await api(`/products/${productId}/review-eligibility`)); else setEligibility({eligible:false,already_reviewed:false}) }
    catch(e) { setError(e.message) } finally { setLoading(false) }
  }
  useEffect(() => { setError('');load() }, [productId,user,page])
  async function submit(e) {
    e.preventDefault();setBusy(true);setError('');setMessage('')
    let reviewId = eligibility.review_id
    try {
      if (!reviewId) { const review=await api(`/products/${productId}/reviews`,{method:'POST',body:form});reviewId=review.id;setEligibility({eligible:false,already_reviewed:true,review_id:review.id}) }
      for(const file of files) { const body=new FormData();body.append('file',file);await api(`/reviews/${reviewId}/photos`,{method:'POST',body}) }
      setFiles([]);setMessage('Your verified purchase review has been saved.');await load()
    } catch(e) {setError(reviewId ? `Review saved. Photo upload needs attention: ${e.message}` : e.message);await load()} finally {setBusy(false)}
  }
  async function remove() {
    setBusy(true);setError('')
    try {await api(`/reviews/${eligibility.review_id}`,{method:'DELETE'});setEligibility({eligible:true,already_reviewed:false});setMessage('Your review was removed.');await load()}
    catch(e){setError(e.message)}finally{setBusy(false)}
  }
  function pickFiles(e) {
    const selected=Array.from(e.target.files || [])
    if(selected.length>3 || selected.some(f=>f.size>5000000)) {setError('Select up to three photos, each no larger than 5 MB.');e.target.value='';return}
    setFiles(selected);setError('')
  }
  return <section className="reviews-section"><div className="section-heading"><div><h2>Ratings & reviews</h2><p>{data.total} submitted review{data.total===1?'':'s'}</p></div>{data.average_rating && <strong className="rating-summary">{data.average_rating} / 5 <small>verified purchases</small></strong>}</div>{data.demo_average_rating && <p className="demo-badge">Demo-order average: {data.demo_average_rating} / 5. Separate from real-purchase ratings.</p>}{error && <p className="error" role="alert">{error}</p>}{message && <p role="status" className="success-message">{message}</p>}{!user ? <p><Link className="text-link" to="/login">Sign in</Link> to review a paid, delivered purchase.</p> : !loading && !eligibility.eligible && !eligibility.already_reviewed ? <p className="price-note">You can write a verified review after this product has been delivered in one of your paid orders.</p> : null}
    {user && (eligibility.eligible || eligibility.already_reviewed) && <form className="review-form panel" onSubmit={submit}>{eligibility.eligible ? <><h3>Share your experience</h3><label>Rating<select value={form.rating} onChange={e=>setForm({...form,rating:Number(e.target.value)})}>{[5,4,3,2,1].map(n=><option key={n} value={n}>{n} star{n===1?'':'s'}</option>)}</select></label><label>Title (optional)<input maxLength={100} value={form.title} onChange={e=>setForm({...form,title:e.target.value})}/></label><label>Your review<textarea required minLength={10} maxLength={2000} value={form.body} onChange={e=>setForm({...form,body:e.target.value})}/></label></> : <h3>Your review has been submitted</h3>}<label>Add photos (up to 3 total, 5 MB each)<input type="file" accept="image/jpeg,image/png,image/webp" multiple onChange={pickFiles} key={message} /></label><div className="actions"><button className="primary" disabled={busy || (eligibility.already_reviewed && !files.length)}>{busy?'Saving…':eligibility.already_reviewed?'UPLOAD PHOTOS':'POST REVIEW'}</button>{eligibility.already_reviewed && <button type="button" disabled={busy} onClick={remove}>Remove my review</button>}</div><p className="price-note">Photos are public with your review. Image location metadata is removed on upload.</p></form>}
    {loading ? <p>Loading reviews…</p> : data.items.length ? data.items.map(r=><article className="customer-review" key={r.id}><div className="actions"><span className="review-stars" aria-label={`${r.rating} out of 5 stars`}>{'★'.repeat(r.rating)}{'☆'.repeat(5-r.rating)}</span><strong>{r.title}</strong></div><p>{r.body}</p><div className="review-photos">{r.photos.map(url=><a key={url} href={assetUrl(url)} target="_blank" rel="noopener noreferrer"><img src={assetUrl(url)} alt="Customer review photo" loading="lazy" /></a>)}</div><p className="price-note">{r.author} · {new Date(r.created_at).toLocaleDateString('en-IN')} · <span>{r.is_demo?'Verified demo order':'Verified purchase'}</span></p></article>) : <p className="price-note">No reviews yet. Reviews will appear here after actual submissions; none are pre-filled.</p>}{data.total>10 && <div className="pagination"><button disabled={page===1} onClick={()=>setPage(page-1)}>Previous</button><span>Page {page}</span><button disabled={page*10>=data.total} onClick={()=>setPage(page+1)}>Next</button></div>}</section>
}
