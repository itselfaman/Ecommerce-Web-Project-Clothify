import { money } from '../lib/api'
export default function ProductPrice({ product, detailed = false }) {
  const discounted = product.mrp_paise > product.price_paise
  return <div className="product-pricing"><div className="price-line"><strong className="price">{money(product.price_paise)}</strong>{discounted && <><del aria-label={`Original price ${money(product.mrp_paise)}`}>{money(product.mrp_paise)}</del><span className="discount-badge">{product.discount_percent}% off</span></>}</div>
    {detailed && <>{discounted && <p className="saving">Save {money(product.mrp_paise - product.price_paise)} against the source list price.</p>}{product.price_variant && <p className="price-note">Price shown for: {product.price_variant}. Other sizes or colours may differ.</p>}{product.price_checked_at && <p className="price-note">Source price checked {new Date(product.price_checked_at).toLocaleString('en-IN')}. Prices and offers can change.</p>}{product.source_url && <a className="source-link" href={product.source_url} target="_blank" rel="noopener noreferrer">Check price at {product.brand}</a>}</>}
  </div>
}
