import { useEffect } from 'react'
import { Routes, Route, Link, useLocation } from 'react-router-dom'
import Navbar from './Components/Navbar'
import Footer from './Components/Footer'
import Homepage from './Pages/Homepage'
import Cart from './Pages/Cart'
import ProductDetails from './Pages/ProductDetails'
import Login from './Pages/Auth/Login'
import About from './Pages/About'
import Shop from './Pages/Shop'
import Contact from './Pages/Contact'
import Wishlist from './Pages/Wishlist'
import Orders from './Pages/Orders'
import Admin from './Pages/Admin'
import Addresses from './Pages/Addresses'
export default function App() {
  const { pathname } = useLocation()
  useEffect(() => { window.scrollTo({ top: 0 }) }, [pathname])
  return <div className="app"><Navbar /><main className="app-main"><Routes>
    <Route path="/" element={<Homepage />} /><Route path="/shop" element={<Shop />} />
    <Route path="/login" element={<Login />} /><Route path="/signup" element={<Login />} />
    <Route path="/cart" element={<Cart />} /><Route path="/product/:id" element={<ProductDetails />} />
    <Route path="/wishlist" element={<Wishlist />} /><Route path="/orders" element={<Orders />} />
    <Route path="/addresses" element={<Addresses />} /><Route path="/admin/*" element={<Admin />} /><Route path="/about" element={<About />} />
    <Route path="/contact" element={<Contact />} /><Route path="*" element={<div className="page empty"><h1>Page not found</h1><Link to="/shop">Back to shop</Link></div>} />
  </Routes></main><Footer /></div>
}
