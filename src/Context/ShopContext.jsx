import { createContext, useEffect, useRef, useState } from 'react'
import { toast } from 'react-toastify'
import { api } from '../lib/api'

export const ShopContext = createContext()
export default function ShopContextProvider({ children }) {
  const [user, setUser] = useState(null)
  const [authLoading, setAuthLoading] = useState(true)
  const [authError, setAuthError] = useState('')
  const [cart, setCart] = useState([])
  const [wishlist, setWishlist] = useState([])
  const [busy, setBusy] = useState(false)
  const cartRef = useRef([])
  const queue = useRef(Promise.resolve())
  const generation = useRef(0)
  function saveCart(items) { cartRef.current = items; setCart(items) }
  async function refreshAccount() {
    const version = generation.current
    const [items, saved] = await Promise.all([api('/cart'), api('/wishlist')])
    if (version === generation.current) { saveCart(items); setWishlist(saved) }
  }
  useEffect(() => {
    let alive = true
    // Remove the old password-based demo storage during migration.
    localStorage.removeItem('users')
    localStorage.removeItem('loggedUser')
    api('/auth/me').then(async value => {
      if (alive) { setUser(value); await refreshAccount() }
    }).catch(error => {
      if (alive && error.status !== 401) setAuthError('Cannot reach your account. Please check the API connection and reload.')
    }).finally(() => { if (alive) setAuthLoading(false) })
    return () => { alive = false }
  }, [])
  async function signIn(body) {
    const value = await api(body.otp ? '/auth/verify-otp' : '/auth/login', { method: 'POST', body })
    generation.current += 1
    setUser(value)
    setAuthError('')
    await refreshAccount()
    return value
  }
  async function logout() {
    await queue.current
    await api('/auth/logout', { method: 'POST' })
    generation.current += 1
    setUser(null); saveCart([]); setWishlist([])
  }
  function mutate(action) {
    if (!user) { toast.info('Please sign in to continue.'); return Promise.resolve() }
    const version = generation.current
    queue.current = queue.current.then(async () => {
      if (version !== generation.current) return
      setBusy(true)
      try { await action() } catch (error) { toast.error(error.message) } finally { setBusy(false) }
    })
    return queue.current
  }
  const setQuantity = (variantId, quantity) => api(`/cart/variants/${variantId}`, { method: 'PUT', body: { quantity } }).then(saveCart)
  const addToCart = (product, selectedVariant) => mutate(async () => {
    let variantId = selectedVariant?.id || product.default_variant_id
    if (!variantId) {
      const details = await api(`/products/${product.id}`)
      const active = details.variants.filter(v => v.active)
      if (active.length !== 1) throw new Error('Choose a size and colour on the product page first.')
      variantId = active[0].id
    }
    await setQuantity(variantId, (cartRef.current.find(i => i.variant_id === variantId)?.amount || 0) + 1)
    toast.success('Added to your bag')
  })
  const increaseQuantity = variantId => mutate(() => setQuantity(variantId, (cartRef.current.find(i => i.variant_id === variantId)?.amount || 0) + 1))
  const decreaseQuantity = variantId => mutate(() => setQuantity(variantId, Math.max(0, (cartRef.current.find(i => i.variant_id === variantId)?.amount || 0) - 1)))
  const removeFromCart = variantId => mutate(() => setQuantity(variantId, 0))
  const clearCart = () => mutate(async () => saveCart(await api('/cart', { method: 'DELETE' })))
  const toggleWishlist = product => mutate(async () => {
    setWishlist(await api(`/wishlist/${product.id}`, { method: wishlist.some(i => i.id === product.id) ? 'DELETE' : 'PUT' }))
  })
  const quantity = cart.reduce((sum, item) => sum + item.amount, 0)
  const totalPaise = cart.reduce((sum, item) => sum + item.price_paise * item.amount, 0)
  return <ShopContext.Provider value={{ user, authLoading, authError, signIn, logout, cart, wishlist, busy,
    addToCart, increaseQuantity, decreaseQuantity, removeFromCart, clearCart, toggleWishlist,
    quantity, totalPaise, refreshAccount }}>{children}</ShopContext.Provider>
}
