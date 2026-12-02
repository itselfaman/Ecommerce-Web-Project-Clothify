import { api } from './api'
let scriptPromise
function loadCheckout() {
  if (window.Razorpay) return Promise.resolve()
  if (!scriptPromise) scriptPromise = new Promise((resolve, reject) => {
    const script = document.createElement('script')
    script.src = 'https://checkout.razorpay.com/v1/checkout.js'
    script.onload = resolve
    script.onerror = () => { scriptPromise = null; script.remove(); reject(new Error('Could not load payment checkout. Please retry.')) }
    document.head.appendChild(script)
  })
  return scriptPromise
}
export async function payForOrder(orderId) {
  const options = await api(`/orders/${orderId}/payment`)
  await loadCheckout()
  return new Promise((resolve, reject) => {
    let settled = false
    const checkout = new window.Razorpay({ ...options, name: 'Clothify', description: 'Your Clothify order',
      prefill: { email: options.email }, theme: { color: '#4f46e5' },
      handler: async result => {
        settled = true
        try { resolve(await api(`/orders/${orderId}/verify`, { method: 'POST', body: {
          razorpay_payment_id: result.razorpay_payment_id, razorpay_signature: result.razorpay_signature,
        } })) } catch (error) { reject(error) }
      }, modal: { ondismiss: () => { if (!settled) { settled = true; reject(new Error('Checkout closed. Your unpaid order is saved in My orders; you can retry there.')) } } },
    })
    checkout.on('payment.failed', () => { /* Checkout shows provider errors and allows another attempt. */ })
    checkout.open()
  })
}
