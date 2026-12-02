import { useEffect, useRef } from 'react'
import { FiX } from 'react-icons/fi'
export default function Dialog({ open, onClose, title, children, wide = false }) {
  const ref = useRef(null)
  useEffect(() => {
    if (open && ref.current && !ref.current.open) ref.current.showModal()
    if (!open && ref.current?.open) ref.current.close()
  }, [open])
  useEffect(() => {
    if (!open) return
    const previous = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { document.body.style.overflow = previous }
  }, [open])
  return <dialog ref={ref} className={wide ? 'commerce-dialog wide-dialog' : 'commerce-dialog'} aria-label={title} onCancel={e => { e.preventDefault(); onClose() }} onClick={e => { if (e.target === e.currentTarget) onClose() }}><div className="dialog-heading"><h2>{title}</h2><button className="icon-button" aria-label="Close dialog" onClick={onClose} type="button"><FiX /></button></div>{children}</dialog>
}
