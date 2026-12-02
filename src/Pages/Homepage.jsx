import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { FiCheckCircle, FiHeart, FiLayers } from 'react-icons/fi'
import Hero from '../Components/Hero'
import { ProductCard } from '../Components/ProductList'
import { api } from '../lib/api'
const categories = [
  ['The denim edit', 'Jeans', 'Men'], ['Everyday tees', 'T-Shirts', 'Men'],
  ['Dress-up days', 'Dresses', 'Women'], ['Modern Indian', 'Kurta Sets', 'Women'],
  ['Little trendsetters', 'Dresses', 'Kids'], ['Shirt stories', 'Shirts', 'Men'],
  ['Top of your list', 'Tops', 'Women'], ['Cosy layers', 'Sweaters', 'Men'],
  ['Saree statements', 'Sarees', 'Women'], ['Playtime favourites', 'Co-ord Sets', 'Kids'],
]
const brandLooks = [["Levi's", 'Jeans', 'Men', 'THE ORIGINAL DENIM MOOD'], ['ONLY', 'Dresses', 'Women', 'FOR YOUR MAIN-CHARACTER DAYS'], ['U.S. Polo Assn.', 'Shirts', 'Men', 'EFFORTLESSLY CLASSIC'], ['Libas', 'Kurta Sets', 'Women', 'A LITTLE EVERYDAY ELEGANCE'], ['Gini & Jony', 'Co-ord Sets', 'Kids', 'BIG STYLE, LITTLE PEOPLE']]
const fallbackWomen = '/products/brands/5bdb2767f8e0c0bc786ac480.jpg'
const fallbackMen = '/products/brands/c081e092b013dedc74ba0050.jpg'
export default function Homepage() {
  const [products, setProducts] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setLoading(true); setError('')
    Promise.all([api('/products?limit=100', { signal: controller.signal }), api('/products?limit=100&page=2', { signal: controller.signal })])
      .then(([first, second]) => setProducts([...first.items, ...second.items]))
      .catch(e => { if (e.name !== 'AbortError') setError('The collection could not be loaded. Please try again.') })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [retry])
  const find = (category, audience, brand) => products.find(p => p.category === category && p.audience === audience && (!brand || p.brand === brand))
  const maxOff = Math.max(0, ...products.map(p => p.discount_percent))
  const deals = products.filter(p => p.discount_percent > 0).sort((a,b) => b.discount_percent - a.discount_percent)
  const featured = []
  for (const audience of ['Women', 'Men', 'Kids']) featured.push(...deals.filter(p => p.audience === audience).slice(0,2))
  return <div className="fashion-home">
    <div className="announcement-strip"><span>THE CLOTHIFY COLLECTIVE</span><p>Your favourite brands. A fresh perspective.</p><Link to="/shop">Discover your next favourite</Link></div>
    <div className="home-shell"><div className="campaign-title"><span>THE STYLE EDIT</span><span>FASHION FOR EVERY VERSION OF YOU</span><span>MEN · WOMEN · KIDS</span></div>
      <Hero womenImage={fallbackWomen} menImage={fallbackMen} maxDiscount={maxOff} />
      <div className="hero-footnote"><span>BRANDED STYLE. EVERYDAY CHOICES.</span><Link to="/shop?on_sale=true">Find your style steal</Link></div>
      <div className="value-ribbon"><span><FiLayers />Five labels. Endless outfit possibilities.</span><span><FiHeart />Save it today. Style it your way.</span><span><FiCheckCircle />Source-linked prices. No guesswork.</span></div>
      {error && <div className="collection-error" role="alert"><p>{error}</p><button onClick={() => setRetry(retry + 1)}>Reload collection</button></div>}
      <section className="home-section" id="brands"><div className="home-heading"><div><p>THE LABELS YOU LOVE</p><h2>BIG BRANDS. BIGGER MOODS.</h2></div><Link to="/shop">View all brands</Link></div>
        <div className="brand-editorials">{brandLooks.map(([brand, category, audience, tagline]) => {
          const product = find(category, audience, brand) || products.find(p => p.brand === brand)
          const discounts = products.filter(p => p.brand === brand).map(p => p.discount_percent)
          const discount = Math.max(0, ...discounts)
          return <Link className="brand-editorial" key={brand} to={`/shop?brand=${encodeURIComponent(brand)}`}><div className="brand-editorial-image">{product ? <img src={product.image} alt={`${brand} ${category}`} loading="lazy" /> : <div className="image-skeleton" />}</div><div className={`brand-wordmark brand-${brand.toLowerCase().replace(/[^a-z]/g,'')}`}>{brand}</div><div className="brand-editorial-caption"><span>{tagline}</span><strong>{discount > 0 ? `UP TO ${discount}% OFF` : 'EXPLORE THE COLLECTION'}</strong><p>Shop the brand</p></div></Link>
        })}</div>
      </section>
      <section className="home-section"><div className="home-heading"><div><p>A LITTLE SOMETHING FOR EVERY PLAN</p><h2>SHOP BY CATEGORY</h2></div><Link to="/shop">Explore all clothing</Link></div>
        <div className="category-editorials">{categories.map(([title, category, audience], i) => {
          const p = find(category, audience)
          const off = Math.max(0, ...products.filter(p => p.category === category && p.audience === audience).map(p => p.discount_percent))
          return <Link key={title} className={`category-editorial category-tone-${i % 4}`} to={`/shop?${new URLSearchParams({ category, audience })}`}><div>{p ? <img src={p.image} alt={`${audience} ${category}`} loading="lazy" /> : <div className="image-skeleton" />}</div><section><span>{audience.toUpperCase()}</span><h3>{title}</h3><strong>{off > 0 ? `Up to ${off}% off` : category}</strong><p>Shop now</p></section></Link>
        })}</div>
      </section>
      <section className="wardrobe-banner"><div><p>ONE WARDROBE. SO MANY POSSIBILITIES.</p><h2>Wear what feels<br /><em>like you.</em></h2><Link className="hero-cta" to="/shop?category=Co-ord+Sets">FIND YOUR NEXT FIT</Link></div><div className="wardrobe-collage">{['Women', 'Kids', 'Men'].map((a,i) => { const p = find(i === 0 ? 'Tops' : i === 1 ? 'Co-ord Sets' : 'Jeans', a); return p ? <img key={a} src={p.image} alt={`${a} outfit inspiration`} loading="lazy" /> : <div key={a} className="image-skeleton" /> })}</div></section>
      <section className="home-section"><div className="home-heading"><div><p>GOOD FINDS. GREAT PRICES.</p><h2>YOUR NEXT STYLE STEAL</h2></div><Link to="/shop?on_sale=true&sort=discount_desc">Shop all offers</Link></div>{loading ? <div className="home-featured-grid">{Array.from({length:6}, (_,i) => <div key={i} className="image-skeleton" />)}</div> : <div className="home-featured-grid">{featured.map(product => <ProductCard key={product.id} product={product} />)}</div>}</section>
      <div className="home-endcap"><span className="brand-word">clothify<span>.</span></span><p>Different people. Different styles. One happy wardrobe.</p><Link to="/shop">MAKE IT YOURS</Link></div>
    </div>
  </div>
}
