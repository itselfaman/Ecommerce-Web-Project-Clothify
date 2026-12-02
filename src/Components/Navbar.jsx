import { useContext, useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { FiChevronDown, FiHeart, FiMenu, FiSearch, FiShoppingBag, FiUser, FiX } from 'react-icons/fi'
import { toast } from 'react-toastify'
import { ShopContext } from '../Context/ShopContext'
import { api } from '../lib/api'
const menus = {
  Men: [{ title: 'TOPWEAR', items: ['T-Shirts', 'Polo Shirts', 'Shirts', 'Sweatshirts', 'Hoodies'] }, { title: 'BOTTOMWEAR', items: ['Jeans', 'Trousers', 'Cargo Trousers', 'Joggers & Track Pants', 'Shorts'] }, { title: 'LAYER UP', items: ['Jackets', 'Coats & Blazers', 'Sweaters'] }, { title: 'INNERWEAR & ESSENTIALS', items: ['Briefs', 'Trunks', 'Boxers', 'Vests', 'Handkerchiefs', 'Socks', 'Thermals'] }],
  Women: [{ title: 'WESTERN WEAR', items: ['Dresses', 'Tops', 'Shirts', 'T-Shirts', 'Jumpsuits'] }, { title: 'INDIAN & FUSION', items: ['Kurtas', 'Kurta Sets', 'Sarees', 'Lehengas', 'Co-ord Sets'] }, { title: 'EVERYDAY ESSENTIALS', items: ['Jeans', 'Trousers', 'Skirts', 'Jackets', 'Sweaters'] }, { title: 'INNERWEAR & COMFORT', items: ['Bras', 'Panties', 'Innerwear Sets', 'Leggings', 'Nightwear', 'Socks'] }],
  Kids: [{ title: 'EVERYDAY PLAY', items: ['T-Shirts', 'Shirts', 'Polo Shirts', 'Tops'] }, { title: 'LITTLE BIG STYLES', items: ['Dresses', 'Co-ord Sets', 'Dungarees & Rompers', 'Skirts'] }, { title: 'READY FOR ANYTHING', items: ['Jeans', 'Shorts', 'Trousers', 'Sweatshirts', 'Jackets'] }],
}
const initialBrands = ["Levi's", 'U.S. Polo Assn.', 'ONLY', 'Libas', 'Gini & Jony']
export default function Navbar() {
  const { user, quantity, logout, authLoading } = useContext(ShopContext)
  const [brands, setBrands] = useState(initialBrands)
  useEffect(() => {
    const controller = new AbortController()
    api('/catalog/filters', { signal: controller.signal }).then(data => setBrands(data.brands)).catch(() => {})
    return () => controller.abort()
  }, [])
  const [mobileOpen, setMobileOpen] = useState(false)
  const [activeMenu, setActiveMenu] = useState('')
  const [profileOpen, setProfileOpen] = useState(false)
  const [query, setQuery] = useState('')
  const location = useLocation()
  const navigate = useNavigate()
  useEffect(() => {
    setActiveMenu(''); setMobileOpen(false); setProfileOpen(false)
    setQuery(new URLSearchParams(location.search).get('q') || '')
  }, [location.pathname, location.search])
  function search(event) {
    event.preventDefault()
    navigate(query.trim() ? `/shop?q=${encodeURIComponent(query.trim())}` : '/shop')
    setActiveMenu(''); setMobileOpen(false)
    window.scrollTo({ top: 0 })
  }
  return <header className="site-header">
    <div className="nav-inner">
      <button className="menu-toggle icon-button" aria-label={mobileOpen ? 'Close navigation' : 'Open navigation'} aria-expanded={mobileOpen} onClick={() => setMobileOpen(!mobileOpen)}>{mobileOpen ? <FiX /> : <FiMenu />}</button>
      <Link className="brand" to="/" aria-label="Clothify home"><span className="brand-symbol">c</span><span className="brand-word">clothify<span>.</span></span></Link>
      <nav className={mobileOpen ? 'main-navigation is-open' : 'main-navigation'} aria-label="Main navigation" onClick={e => { if (e.target.closest('a')) window.scrollTo({ top: 0 }) }} onMouseLeave={() => setActiveMenu('')} onKeyDown={e => { if (e.key === 'Escape') setActiveMenu('') }}>
        {Object.entries(menus).map(([audience, groups]) => <div className="nav-category" key={audience} onMouseEnter={() => setActiveMenu(audience)}>
          <button className={activeMenu === audience || new URLSearchParams(location.search).get('audience') === audience ? 'nav-category-trigger selected' : 'nav-category-trigger'} aria-expanded={activeMenu === audience} aria-controls={`menu-${audience}`} onKeyDown={e => { if (e.key === 'ArrowDown') { e.preventDefault(); setActiveMenu(audience) } }} onClick={() => { if (mobileOpen) setActiveMenu(activeMenu === audience ? '' : audience); else { navigate(`/shop?audience=${audience}`); window.scrollTo({ top: 0 }) } }}>{audience}<FiChevronDown /></button>
          {activeMenu === audience && <div className="mega-menu" id={`menu-${audience}`}><div className="mega-menu-inner">
            {groups.map(group => <section key={group.title}><h2>{group.title}</h2>{group.items.map(category => <Link key={category} to={`/shop?${new URLSearchParams({ audience, category })}`}>{category}</Link>)}</section>)}
            {groups.length < 4 && <section className="mega-feature"><span className="eyebrow">THE {audience.toUpperCase()} EDIT</span><h2>Good style.<br />Great company.</h2><Link className="text-link" to={`/shop?audience=${audience}`}>Shop all {audience.toLowerCase()}</Link></section>}
          </div></div>}
        </div>)}
        <div className="nav-category" onMouseEnter={() => setActiveMenu('Brands')}><button className="nav-category-trigger" aria-expanded={activeMenu === 'Brands'} aria-controls="menu-Brands" onClick={() => setActiveMenu('Brands')}>Brands<FiChevronDown /></button>{activeMenu === 'Brands' && <div id="menu-Brands" className="mega-menu brand-menu"><h2>YOUR FAVOURITE LABELS</h2>{brands.map(brand => <Link key={brand} to={`/shop?brand=${encodeURIComponent(brand)}`}>{brand}</Link>)}</div>}</div>
        <Link className="sale-nav" to="/shop?on_sale=true">Style steals<span>SALE</span></Link>
      </nav>
      <form className="header-search" role="search" onSubmit={search}><FiSearch aria-hidden="true" /><input aria-label="Search for products, brands and clothing" placeholder="Search for products, brands and more" value={query} onChange={e => setQuery(e.target.value)} maxLength={120} /><button aria-label="Submit search" type="submit"><FiSearch /></button></form>
      <div className="nav-account"><div className="profile-wrapper"><button className="header-action" aria-label="Your profile" aria-expanded={profileOpen} aria-controls="profile-menu" onClick={() => setProfileOpen(!profileOpen)}><FiUser /><span>Profile</span></button>{profileOpen && <div id="profile-menu" className="profile-menu"><strong>{user ? `Hi, ${user.name}` : 'Welcome to Clothify'}</strong><p>{user ? user.email : 'Your favourites, all in one place.'}</p>{!authLoading && !user && <Link className="outline-primary" to="/login">LOGIN / SIGN UP</Link>}<Link to="/orders">My orders</Link><Link to="/addresses">Saved addresses</Link><Link to="/wishlist">My wishlist</Link>{user?.role === 'admin' && <Link to="/admin">Admin panel</Link>}{user && <button onClick={async () => { try { await logout(); setProfileOpen(false); navigate('/') } catch (e) { toast.error(e.message) } }}>Sign out</button>}</div>}</div>
        <Link className="header-action wishlist-header" to="/wishlist"><FiHeart /><span>Wishlist</span></Link>
        <Link className="header-action bag-header" to="/cart" aria-label={`Shopping bag, ${quantity} items`}><span className="bag-icon"><FiShoppingBag />{quantity > 0 && <span className="bag-count">{quantity}</span>}</span><span>Bag</span></Link>
      </div>
    </div>
  </header>
}
