import { useContext, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { FiChevronLeft, FiChevronRight, FiHeart, FiSearch, FiShoppingBag } from 'react-icons/fi'
import { ShopContext } from '../Context/ShopContext'
import { api } from '../lib/api'
import ProductPrice from '../Components/ProductPrice'
import { ProductCard } from '../Components/ProductList'
import { DeliveryCheck } from '../Components/AddressForm'
import SizeGuide from '../Components/SizeGuide'
import Reviews from '../Components/Reviews'
import Dialog from '../Components/Dialog'
export default function ProductDetails() {
  const { id } = useParams()
  const { addToCart, toggleWishlist, wishlist, busy } = useContext(ShopContext)
  const [product,setProduct] = useState(null)
  const [recommendations,setRecommendations] = useState([])
  const [error,setError] = useState('')
  const [selectedColor,setSelectedColor] = useState('')
  const [variantId,setVariantId] = useState(null)
  const [imageIndex,setImageIndex] = useState(0)
  const [zoomOpen,setZoomOpen] = useState(false)
  const [zoomed,setZoomed] = useState(false)
  useEffect(() => {
    const controller=new AbortController()
    setProduct(null);setError('');setVariantId(null);setImageIndex(0);setZoomOpen(false)
    api(`/products/${id}`,{signal:controller.signal}).then(p=>{
      setProduct(p)
      const active=p.variants.filter(v=>v.active)
      const first=active.find(v=>v.stock>0)||active[0]
      setSelectedColor(first?.color||'')
      if(active.length===1)setVariantId(active[0].id)
    }).catch(e=>{if(e.name!=='AbortError')setError(e.message)})
    api(`/products/${id}/recommendations`,{signal:controller.signal}).then(r=>setRecommendations(r.items)).catch(()=>setRecommendations([]))
    return ()=>controller.abort()
  },[id])
  if(error)return <div className="page empty"><p role="alert">{error}</p><Link to="/shop">Back to shop</Link></div>
  if(!product)return <div className="page">Loading product…</div>
  const variants=product.variants.filter(v=>v.active)
  const selected=variants.find(v=>v.id===variantId)
  const colors=[...new Set(variants.map(v=>v.color))]
  const images=[...new Set([product.image,...(product.gallery||[]),...variants.map(v=>v.image).filter(Boolean)])]
  const image=images[imageIndex]||images[0]
  const priced=selected?{...product,price_paise:selected.price_paise,mrp_paise:selected.mrp_paise,discount_percent:Math.round(100*(1-selected.price_paise/selected.mrp_paise)),price_variant:`${selected.size} / ${selected.color}`,source_url:selected.source_url||product.source_url}:product
  const moveImage=delta=>setImageIndex((imageIndex+delta+images.length)%images.length)
  return <div className="page product-page"><nav className="breadcrumbs" aria-label="Breadcrumb"><Link to="/shop">Clothing</Link><span>/</span><Link to={`/shop?audience=${product.audience}`}>{product.audience}</Link><span>/</span><Link to={`/shop?category=${encodeURIComponent(product.category)}`}>{product.category}</Link></nav>
    <div className="detail"><section className="product-gallery" aria-label="Product photographs"><button className="gallery-main" onClick={()=>{setZoomed(false);setZoomOpen(true)}} aria-label="Zoom product photograph"><img src={image} alt={`${product.brand} ${product.name}, view ${imageIndex+1}`} fetchPriority="high"/><span><FiSearch/>Click to zoom</span></button><div className="gallery-thumbnails">{images.length>1&&<button className="icon-button" aria-label="Previous photograph" onClick={()=>moveImage(-1)}><FiChevronLeft/></button>}{images.map((src,index)=><button key={src} aria-pressed={index===imageIndex} onClick={()=>setImageIndex(index)} aria-label={`Show product photograph ${index+1}`}><img src={src} alt="" /></button>)}{images.length>1&&<button className="icon-button" aria-label="Next photograph" onClick={()=>moveImage(1)}><FiChevronRight/></button>}</div></section>
    <section className="product-purchase"><p className="eyebrow">{product.brand}</p><h1>{product.name}</h1><p className="product-subtitle">{product.audience} · {product.category}</p><ProductPrice product={priced} detailed/>
      <div className="variant-picker"><div className="section-heading"><h2>SELECT COLOUR</h2><SizeGuide key={id} product={product}/></div><div className="color-options">{colors.map(color=><button key={color} aria-pressed={selectedColor===color} onClick={()=>{setSelectedColor(color);setVariantId(null);const v=variants.find(v=>v.color===color&&v.image);if(v){const index=images.indexOf(v.image);if(index>=0)setImageIndex(index)}}}>{color}</button>)}</div><h2>SELECT SIZE</h2><div className="size-options">{variants.filter(v=>v.color===selectedColor).map(v=><button key={v.id} aria-pressed={variantId===v.id} disabled={v.stock===0} onClick={()=>{setVariantId(v.id);if(v.image){const index=images.indexOf(v.image);if(index>=0)setImageIndex(index)}}}>{v.size}{v.stock===0&&<small>Sold out</small>}</button>)}</div>{selected?<p className="stock-message">Selected: {selected.size} / {selected.color}</p>:<p className="price-note">Choose a size to see its price and add it to your bag.</p>}</div>
      <div className="actions purchase-actions"><button className="primary" disabled={busy||!selected||selected.stock===0} onClick={()=>addToCart(product,selected)}><FiShoppingBag/>ADD TO BAG</button><button disabled={busy} onClick={()=>toggleWishlist(product)}><FiHeart/>{wishlist.some(p=>p.id===product.id)?'SAVED TO WISHLIST':'WISHLIST'}</button></div>
      <DeliveryCheck subtotal={selected?.price_paise||product.price_paise}/><section className="product-description"><h2>PRODUCT DETAILS</h2><p>{product.description.replace(' Source variant availability is not synchronized; Clothify uses sample demo stock.', '')}</p><p className="price-note">Brand sizes, source availability and prices can change. Your selected size and colour are saved with your order.</p></section>
    </section></div>
    <Dialog open={zoomOpen} onClose={()=>setZoomOpen(false)} title={`${product.name} — photo ${imageIndex+1}`} wide><div className="zoom-toolbar"><button onClick={()=>moveImage(-1)} disabled={images.length<2}>Previous</button><button aria-pressed={zoomed} onClick={()=>setZoomed(!zoomed)}>{zoomed?'Fit image':'Zoom in'}</button><button onClick={()=>moveImage(1)} disabled={images.length<2}>Next</button></div><div className={zoomed?'zoom-image enlarged':'zoom-image'}><img src={image} alt={`${product.name}, enlarged view`}/></div></Dialog>
    <Reviews key={`reviews-${id}`} productId={id}/>
    {!!recommendations.length&&<section className="recommendations-section"><div className="home-heading"><div><p>BETTER TOGETHER</p><h2>COMPLETE THE LOOK</h2></div><Link to={`/shop?audience=${product.audience}`}>Explore more</Link></div><div className="product-grid">{recommendations.map(p=><ProductCard key={p.id} product={p}/>)}</div></section>}
  </div>
}
