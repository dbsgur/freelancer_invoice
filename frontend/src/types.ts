export type User = {
  id: number
  email: string
  name: string
  business_name: string
  business_number: string
  phone: string
  bank_account: string
  plan: 'free' | 'pro'
}

export type ClientBrief = { id: number; name: string; company: string }
export type Client = ClientBrief & { email: string; phone: string; memo: string }

export type QuoteItem = { id?: number; description: string; quantity: number; unit_price: number }
export type QuoteStatus = 'draft' | 'sent' | 'accepted' | 'rejected'
export type Quote = {
  id: number
  number: string
  client: ClientBrief
  title: string
  issue_date: string
  valid_until: string | null
  tax_mode: TaxMode
  notes: string
  status: QuoteStatus
  items: QuoteItem[]
  subtotal: number
  vat: number
  withholding: number
  total: number
  invoiced_amount: number
  invoice_count: number
}

export type TaxMode = 'vat' | 'withholding' | 'none'

export type ContractStatus = 'draft' | 'sent' | 'signed' | 'cancelled'
export type Contract = {
  id: number
  client: ClientBrief
  quote_id: number | null
  title: string
  body: string
  amount: number
  start_date: string | null
  end_date: string | null
  status: ContractStatus
  signed_at: string | null
}

export type Payment = { id: number; amount: number; paid_at: string; method: string; memo: string }
export type InvoiceStatus = 'unpaid' | 'partial' | 'paid' | 'overdue'
export type Invoice = {
  id: number
  number: string
  client: ClientBrief
  quote_id: number | null
  contract_id: number | null
  title: string
  amount: number
  issue_date: string
  due_date: string
  memo: string
  status: InvoiceStatus
  paid_amount: number
  balance: number
  payments: Payment[]
}

export type Dashboard = {
  outstanding: number
  overdue_amount: number
  overdue_count: number
  received_this_month: number
  open_quotes: number
  open_quotes_amount: number
  monthly: { month: string; received: number }[]
  upcoming: Invoice[]
}

export type Plan = { id: 'free' | 'pro'; name: string; price_monthly: number; client_limit: number | null; features: string[] }
