import { useState } from 'react'
import Dialog from './Dialog'
export default function SizeGuide({ product }) {
  const [open,setOpen] = useState(false)
  const guide = product.size_guide || {}
  const [unit,setUnit] = useState(guide.unit || 'cm')
  const rows = guide.rows || []
  const columns = [['chest','Chest / bust'],['waist','Waist'],['hips','Hips / seat'],['length','Length']].filter(([key]) => rows.some(r => r[key]))
  const convert = text => {
    if (!text) return '—'
    if ((guide.unit || 'cm') === unit) return text
    return String(text).replace(/\d+(\.\d+)?/g, n => (Number(n) * (unit === 'cm' ? 2.54 : 1/2.54)).toFixed(1))
  }
  return <><button className="text-link" onClick={() => {setUnit(guide.unit || 'cm');setOpen(true)}}>SIZE GUIDE</button><Dialog open={open} onClose={() => setOpen(false)} title={`${product.brand} — ${product.category} size guide`} wide><p>{guide.measurement_type === 'garment' ? 'Garment reference measurements' : 'Body reference measurements'}. Use the source chart for this style; sizing differs between brands.</p>{rows.length > 0 && <><div className="actions unit-switch"><button aria-pressed={unit==='cm'} onClick={() => setUnit('cm')}>Centimetres</button><button aria-pressed={unit==='in'} onClick={() => setUnit('in')}>Inches</button></div><div className="table-wrap"><table><thead><tr><th>Size</th>{columns.map(([key,label]) => <th key={key}>{label} ({unit})</th>)}</tr></thead><tbody>{rows.map((r,i) => <tr key={`${r.size}-${i}`}><td>{r.size}</td>{columns.map(([key]) => <td key={key}>{convert(r[key])}</td>)}</tr>)}</tbody></table></div></>}{guide.image && <img className="brand-size-image" src={guide.image} alt={`${product.brand} official size chart`} />}<p className="price-note">{guide.note}</p>{guide.source_url && <a className="source-link" href={guide.source_url} target="_blank" rel="noopener noreferrer">Open the brand's size reference</a>}<div className="measurement-tips"><h3>How to measure</h3><p><strong>Chest / bust:</strong> Measure around the fullest part, keeping the tape level.</p><p><strong>Waist:</strong> Measure your natural waist without pulling the tape tight.</p><p><strong>Hips:</strong> Measure around the widest part while standing straight.</p><p><strong>Length:</strong> Compare a well-fitting garment against the brand's stated measurement. Kids' age labels are a starting point; check actual measurements.</p></div></Dialog></>
}
