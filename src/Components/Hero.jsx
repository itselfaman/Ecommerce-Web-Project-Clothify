import { Link } from 'react-router-dom'
export default function Hero({ womenImage, menImage, maxDiscount }) {
  return <section className="fashion-hero" aria-label="The big style edit">
    <div className="hero-photo hero-photo-women"><img src={womenImage} alt="Denim dress from the ONLY collection" fetchPriority="high" /><Link to="/shop?audience=Women" className="hero-photo-link">THE WOMEN'S EDIT</Link></div>
    <div className="hero-editorial"><span className="hero-kicker">GOOD STYLE. GREAT FINDS.</span><p className="hero-season">The wardrobe refresh you deserve</p><h1>THE BIG<br /><span>STYLE</span> EDIT</h1><p className="hero-subtitle">Big labels. Fresh fits. All you.</p>{maxDiscount > 0 && <p className="hero-discount">UP TO <strong>{maxDiscount}% OFF</strong><small>on selected listed styles</small></p>}<Link className="hero-cta" to="/shop">EXPLORE THE EDIT</Link><div className="hero-audiences"><Link to="/shop?audience=Men">MEN</Link><span>·</span><Link to="/shop?audience=Women">WOMEN</Link><span>·</span><Link to="/shop?audience=Kids">KIDS</Link></div></div>
    <div className="hero-photo hero-photo-men"><img src={menImage} alt="Levi's shirt and everyday denim" fetchPriority="high" /><Link to="/shop?audience=Men" className="hero-photo-link">THE MEN'S EDIT</Link><span className="hero-sticker">FIND YOUR<br /><strong>EVERYDAY ICONS</strong></span></div>
  </section>
}
