import { useContext } from 'react'
import { Link } from 'react-router-dom'
import AccountGate from '../Components/AccountGate'
import { ProductCard } from '../Components/ProductList'
import { ShopContext } from '../Context/ShopContext'
export default function Wishlist() {
  const { wishlist } = useContext(ShopContext)
  return <AccountGate><div className="page"><h1>Your wishlist</h1><p>Keep your favourites close.</p>{wishlist.length ? <div className="product-grid">{wishlist.map(product => <ProductCard key={product.id} product={product} />)}</div> : <div className="empty"><p>No saved styles yet.</p><Link to="/shop">Browse the collection</Link></div>}</div></AccountGate>
}
