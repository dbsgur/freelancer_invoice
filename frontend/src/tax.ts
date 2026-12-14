import type { TaxMode } from './types'

/** backend/app/tax.py 와 같은 규칙(정수 연산·절사)으로 계산한다. 바꿀 땐 양쪽을 함께. */
export function computeTax(subtotal: number, mode: TaxMode) {
  if (mode === 'vat') {
    const vat = Math.floor(subtotal / 10)
    return { vat, withholding: 0, total: subtotal + vat }
  }
  if (mode === 'withholding') {
    const income = Math.floor(Math.floor((subtotal * 3) / 100) / 10) * 10
    const local = Math.floor(Math.floor(income / 10) / 10) * 10
    const w = income + local
    return { vat: 0, withholding: w, total: subtotal - w }
  }
  return { vat: 0, withholding: 0, total: subtotal }
}

export const TAX_MODES: { id: TaxMode; label: string; hint: string }[] = [
  { id: 'vat', label: '부가세 10% 별도', hint: '사업자 — 공급가액에 부가세를 더해 청구' },
  { id: 'withholding', label: '원천징수 3.3%', hint: '개인 프리랜서 — 고객이 3.3%를 떼고 지급' },
  { id: 'none', label: '세금 없음', hint: '면세·간이 등 금액 그대로' },
]

export const taxNote = (mode: TaxMode) =>
  mode === 'vat' ? '부가세 포함' : mode === 'withholding' ? '원천징수 3.3% 공제 후' : '세금 없음'
