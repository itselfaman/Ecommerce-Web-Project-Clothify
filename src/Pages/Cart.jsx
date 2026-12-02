import { useContext, useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ShopContext } from '../Context/ShopContext'
import AccountGate from '../Components/AccountGate'
import { AddressForm } from '../Components/AddressForm'
import { api, money } from '../lib/api'
import { payForOrder } from '../lib/payments'
function CartContent() {
  const { cart,quantity,totalPaise,busy,removeFromCart,increaseQuantity,decreaseQuantity,clearCart,refreshAccount }=useContext(ShopContext)
  const [addresses,setAddresses]=useState([])
  const [addressId,setAddressId]=useState('')
  const [showAddress,setShowAddress]=useState(false)
  const [addressLoading,setAddressLoading]=useState(true)
  const [delivery,setDelivery]=useState(null)
  const [deliveryLoading,setDeliveryLoading]=useState(false)
  const [paying,setPaying]=useState(false)
  const [error,setError]=useState('')
  const checkoutRef=useRef(null)
  const navigate=useNavigate()
  async function loadAddresses(selectId) {
    setAddressLoading(true)
    try {const data=await api('/addresses');setAddresses(data);setAddressId(String(selectId||data.find(a=>a.is_default)?.id||data[0]?.id||''))}
    catch(e){setError(e.message)}finally{setAddressLoading(false)}
  }
  useEffect(()=>{loadAddresses()},[])
  const address=addresses.find(a=>a.id===Number(addressId))
  useEffect(()=>{
    if(!address){setDelivery(null);return}
    const controller=new AbortController()
    setDelivery(null);setDeliveryLoading(true);setError('')
    api(`/delivery/${address.pincode}?subtotal_paise=${totalPaise}`,{signal:controller.signal}).then(setDelivery).catch(e=>{if(e.name!=='AbortError')setError(e.message)}).finally(()=>{if(!controller.signal.aborted)setDeliveryLoading(false)})
    return ()=>controller.abort()
  },[addressId,address?.pincode,totalPaise])
  async function checkout(e) {
    e.preventDefault();setPaying(true);setError('')
    const fingerprint=JSON.stringify([addressId,...cart.map(i=>[i.variant_id,i.amount,i.price_paise])])
    if(checkoutRef.current?.fingerprint!==fingerprint)checkoutRef.current={fingerprint,key:crypto.randomUUID()}
    try {
      const order=await api('/orders',{method:'POST',body:{address_id:Number(addressId),checkout_key:checkoutRef.current.key}})
      if(order.status==='pending_payment')await payForOrder(order.id)
      else if(['cancelled','returned'].includes(order.status)){checkoutRef.current=null;throw new Error('That checkout was closed. Please start a new checkout.')}
      await refreshAccount();navigate('/orders')
    }catch(e){setError(e.message)}finally{setPaying(false)}
  }
  const invalid=cart.some(i=>!i.active||!i.variant_active||i.amount>i.stock)
  return <div className="page"><nav className="checkout-steps">BAG <span>—</span> ADDRESS <span>—</span> PAYMENT</nav><h1>Shopping bag</h1>{!cart.length?<div className="empty"><p>Your bag is empty.</p><Link className="primary" to="/shop">EXPLORE THE COLLECTION</Link></div>:<div className="cart-layout"><div><section className="panel"><div className="section-heading"><h2>{quantity} items</h2><button disabled={busy||paying} onClick={clearCart}>Clear bag</button></div>{cart.map(item=><article className="cart-row" key={item.cart_item_id}><Link to={`/product/${item.id}`}><img src={item.image} alt={item.name}/></Link><div><strong className="price-note">{item.brand}</strong><h3>{item.name}</h3><p className="variant-label">Size: {item.size} · Colour: {item.color}</p><p>{money(item.price_paise)}</p>{(!item.active||!item.variant_active)&&<p className="error">This variant is unavailable. Remove it or choose another size.</p>}{item.amount>item.stock&&<p className="error">Only {item.stock} currently available. An unpaid order may already hold a reservation; check My orders.</p>}<button disabled={busy||paying} onClick={()=>removeFromCart(item.variant_id)}>Remove</button></div><div className="quantity"><button aria-label={`Decrease ${item.name}, ${item.size}`} disabled={busy||paying} onClick={()=>decreaseQuantity(item.variant_id)}>−</button><span>{item.amount}</span><button aria-label={`Increase ${item.name}, ${item.size}`} disabled={busy||paying||item.amount>=item.stock} onClick={()=>increaseQuantity(item.variant_id)}>+</button></div><strong>{money(item.price_paise*item.amount)}</strong></article>)}</section>
    <section className="panel checkout-addresses"><div className="section-heading"><h2>Deliver to</h2><button className="outline-primary" disabled={paying} onClick={()=>setShowAddress(!showAddress)}>ADD ADDRESS</button></div>{addressLoading?<p>Loading saved addresses…</p>:addresses.length?<div className="checkout-address-list">{addresses.map(a=><label className={addressId===String(a.id)?'address-choice selected':'address-choice'} key={a.id}><input type="radio" name="address" value={a.id} checked={addressId===String(a.id)} disabled={paying} onChange={()=>setAddressId(String(a.id))}/><span><strong>{a.name} {a.is_default&&<small>DEFAULT</small>}</strong><span>{a.line1}, {a.line2&&`${a.line2}, `}{a.city}, {a.state} – {a.pincode}</span><span>Mobile: {a.phone}</span></span></label>)}</div>:<p>Add a saved address to continue.</p>}<Link className="text-link" to="/addresses">Manage saved addresses</Link></section>{showAddress&&<AddressForm onCancel={()=>setShowAddress(false)} disabled={paying} onSaved={async saved=>{await loadAddresses(saved.id);setShowAddress(false)}}/>}</div>
    <form className="panel checkout" onSubmit={checkout}><h2>PRICE DETAILS ({quantity} items)</h2><p className="section-heading"><span>Items subtotal</span><strong>{money(totalPaise)}</strong></p><p className="section-heading"><span>Shipping</span><strong>{delivery?delivery.shipping_paise?money(delivery.shipping_paise):'FREE':'Choose address'}</strong></p><p className="section-heading"><span>Total</span><strong>{money(totalPaise+(delivery?.shipping_paise||0))}</strong></p>{deliveryLoading&&<p>Checking delivery…</p>}{delivery&&<div className="delivery-summary"><strong>{delivery.serviceable?'Estimated delivery':'Outside service area'}</strong>{delivery.serviceable&&<p>{delivery.earliest_date} – {delivery.latest_date}</p>}<p className="price-note">{delivery.note}</p>{totalPaise<delivery.free_shipping_threshold_paise&&<p>Add {money(delivery.free_shipping_threshold_paise-totalPaise)} for free shipping.</p>}</div>}{error&&<p className="error" role="alert">{error}</p>}<button className="primary" disabled={busy||paying||invalid||!address||!delivery?.serviceable||deliveryLoading}>{paying?'PROCESSING…':'PLACE ORDER & PAY'}</button><Link to="/orders">View orders / retry a payment</Link></form></div>}</div>
}
export default function Cart(){return <AccountGate><CartContent/></AccountGate>}
