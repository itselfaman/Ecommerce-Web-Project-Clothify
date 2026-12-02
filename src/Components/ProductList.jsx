import { useContext, useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { FiHeart, FiShoppingBag, FiSliders, FiX } from 'react-icons/fi'
import { ShopContext } from '../Context/ShopContext'
import { api } from '../lib/api'
import ProductPrice from './ProductPrice'
const PAGE_SIZE = 20
export function ProductCard({ product }) {
  const navigate = useNavigate()
  const { addToCart, toggleWishlist, wishlist, busy } = useContext(ShopContext)
  const saved = wishlist.some(i => i.id === product.id)
  return <article className="product-card">
    <div className="product-visual"><Link className="product-image" to={`/product/${product.id}`}><img src={product.image} alt={`${product.brand} ${product.name}`} loading="lazy" /></Link>
      <button className={saved ? 'card-heart is-saved' : 'card-heart'} aria-label={saved ? `Remove ${product.name} from wishlist` : `Save ${product.name} to wishlist`} aria-pressed={saved} disabled={busy} onClick={() => toggleWishlist(product)}><FiHeart /></button>
      {product.discount_percent > 0 && <span className="image-offer">{product.discount_percent}% OFF</span>}
    </div>
    <div className="product-info"><Link to={`/product/${product.id}`}><p className="product-brand">{product.brand}</p><h3 title={product.name}>{product.name}</h3></Link><p className="product-type">{product.audience} · {product.category}</p><ProductPrice product={product} />
      <button className="card-add-button" disabled={busy || !product.active || product.stock === 0} onClick={() => product.requires_selection ? navigate(`/product/${product.id}`) : addToCart(product)}><FiShoppingBag />{product.stock === 0 ? 'SOLD OUT' : product.requires_selection ? 'SELECT SIZE' : 'ADD TO BAG'}</button>
    </div>
  </article>
}
export default function ProductList() {
  const [params, setParams] = useSearchParams()
  const [data, setData] = useState({ items: [], total: 0 })
  const [facets, setFacets] = useState({ brands: [], categories: [], audiences: ['Men', 'Women', 'Kids'] })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  const [filtersOpen, setFiltersOpen] = useState(false)
  const key = params.toString()
  useEffect(() => { api('/catalog/filters').then(setFacets).catch(() => {}) }, [retry])
  useEffect(() => {
    const controller = new AbortController()
    setLoading(true); setError('')
    const query = new URLSearchParams(key); query.set('limit', PAGE_SIZE)
    api(`/products?${query}`, { signal: controller.signal }).then(setData).catch(e => {
      if (e.name !== 'AbortError') setError(e.message === 'Failed to fetch' ? 'Cannot load the collection. Please check the API connection.' : e.message)
    }).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [key, retry])
  function change(field, value) {
    const next = new URLSearchParams(params)
    next.delete('page')
    if (value) next.set(field, value); else next.delete(field)
    setParams(next)
  }
  function setPrice(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const next = new URLSearchParams(params); next.delete('page')
    for (const field of ['min_price', 'max_price']) {
      if (form.get(field) !== '') next.set(field, Math.round(Number(form.get(field)) * 100))
      else next.delete(field)
    }
    setParams(next)
  }
  const filterKeys = ['q', 'category', 'brand', 'audience', 'min_price', 'max_price', 'on_sale']
  const activeKeys = filterKeys.filter(k => params.has(k))
  const title = params.get('q') ? `Results for “${params.get('q')}”` : [params.get('audience'), params.get('brand'), params.get('category') || 'Clothing'].filter(Boolean).join(' ')
  const page = data.page || 1
  const paginate = value => { const next = new URLSearchParams(params); next.set('page', value); setParams(next); window.scrollTo({ top: 0, behavior: 'smooth' }) }
  const radioGroup = (field, label, values) => <fieldset className="filter-group"><legend>{label}</legend><div className={field === 'category' ? 'filter-options scroll-options' : 'filter-options'}><label className="filter-choice"><input type="radio" name={field} checked={!params.get(field)} onChange={() => change(field, '')} />All {field === 'audience' ? 'shoppers' : field === 'brand' ? 'brands' : 'clothing'}</label>{values.map(value => <label key={value} className="filter-choice"><input type="radio" name={field} checked={params.get(field) === value} onChange={() => change(field, value)} />{value}</label>)}</div></fieldset>
  return <section className="collection listing-collection"><nav className="listing-breadcrumb" aria-label="Breadcrumb"><Link to="/">Home</Link><span>/</span><Link to="/shop">Clothing</Link>{params.get('audience') && <><span>/</span><strong>{params.get('audience')}</strong></>}</nav>
    <div className="listing-title"><h1>{title}</h1><span aria-live="polite">{loading ? 'Finding your style…' : `— ${data.total} items`}</span></div>
    <div className="listing-toolbar"><div className="filter-toolbar-title"><strong>FILTERS</strong>{activeKeys.length > 0 && <button onClick={() => setParams({})}>CLEAR ALL</button>}</div><div className="listing-quick-filters"><button className="mobile-filter-button" onClick={() => setFiltersOpen(!filtersOpen)} aria-expanded={filtersOpen} aria-controls="catalog-filters"><FiSliders />Filters {activeKeys.length ? `(${activeKeys.length})` : ''}</button>{facets.audiences.map(a => <button className={params.get('audience') === a ? 'quick-filter selected' : 'quick-filter'} key={a} onClick={() => change('audience', params.get('audience') === a ? '' : a)}>{a}</button>)}</div><label className="listing-sort"><span>Sort by:</span><select aria-label="Sort products" value={params.get('sort') || 'featured'} onChange={e => change('sort', e.target.value)}><option value="featured">Recommended</option><option value="price_asc">Price: Low to High</option><option value="price_desc">Price: High to Low</option><option value="discount_desc">Better Discount</option></select></label></div>
    <div className="catalog-layout"><aside className={filtersOpen ? 'filter-sidebar expanded' : 'filter-sidebar'} id="catalog-filters"><div className="mobile-filter-heading"><h2>Filters</h2><button className="icon-button" onClick={() => setFiltersOpen(false)} aria-label="Close filters"><FiX /></button></div>
      {radioGroup('audience', 'SHOP FOR', facets.audiences)}
      {radioGroup('category', 'CATEGORIES', facets.categories)}
      {radioGroup('brand', 'BRAND', facets.brands)}
      <form className="filter-group price-filter" key={`${params.get('min_price')}:${params.get('max_price')}`} onSubmit={setPrice}><h2>PRICE</h2><div className="price-inputs"><label>Min (₹)<input name="min_price" type="number" min="0" step="0.01" placeholder="0" defaultValue={params.has('min_price') ? Number(params.get('min_price')) / 100 : ''} /></label><label>Max (₹)<input name="max_price" type="number" min="0" step="0.01" placeholder="Any" defaultValue={params.has('max_price') ? Number(params.get('max_price')) / 100 : ''} /></label></div><button className="outline-primary" type="submit">APPLY PRICE</button></form>
      <fieldset className="filter-group"><legend>DISCOUNT</legend><label className="filter-choice"><input type="checkbox" checked={params.get('on_sale') === 'true'} onChange={e => change('on_sale', e.target.checked ? 'true' : '')} />Discounted styles only</label><button className="text-link" onClick={() => { const next = new URLSearchParams(params); next.set('on_sale','true'); next.set('sort','discount_desc'); next.delete('page'); setParams(next) }}>Explore biggest savings</button></fieldset>
      <p className="catalog-note">Filter by brand, category and price.</p>
    </aside><div className="catalog-results">
      {activeKeys.length > 0 && <div className="active-filter-chips" aria-label="Selected filters">{activeKeys.map(field => <button key={field} onClick={() => change(field, '')}>{field === 'on_sale' ? 'On sale' : field === 'min_price' ? `Min ₹${Number(params.get(field))/100}` : field === 'max_price' ? `Max ₹${Number(params.get(field))/100}` : params.get(field)}<FiX aria-label="Remove filter" /></button>)}</div>}
      {loading ? <div className="product-grid" aria-label="Loading products">{Array.from({length:8}, (_,i) => <div className="product-skeleton" key={i}><div className="image-skeleton" /><span /><span /></div>)}</div> : error ? <div className="empty" role="alert"><p className="error">{error}</p><button onClick={() => setRetry(retry + 1)}>Retry</button></div> : <>
        {data.items.length ? <div className="product-grid">{data.items.map(product => <ProductCard key={product.id} product={product} />)}</div> : <div className="empty"><h2>No matching styles yet</h2><p>Try a different brand, category or price range.</p><button className="primary" onClick={() => setParams({})}>EXPLORE ALL CLOTHING</button></div>}
        {data.total > PAGE_SIZE && <div className="pagination"><span>Page {page} of {Math.ceil(data.total / PAGE_SIZE)}</span><button disabled={page <= 1} onClick={() => paginate(page - 1)}>Previous</button><button disabled={page * PAGE_SIZE >= data.total} onClick={() => paginate(page + 1)}>Next</button></div>}
      </>}
    </div></div>
  </section>
}
