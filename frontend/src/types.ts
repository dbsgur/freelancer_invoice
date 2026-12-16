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

export type ClientBrief = { id: number; name: string; company: string; business_number?: string | null }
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
  share_token: string | null
  accepted_by: string | null
  accepted_at: string | null
  accepted_ip: string | null
  accepted_version: string | null
  change_request: string | null
  change_requested_by: string | null
  change_requested_at: string | null
  sent_at: string | null
  followed_up_at: string | null
  version: string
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
  share_token: string | null
  signed_by: string | null
  signed_at_time: string | null
  signer_ip: string | null
  signed_version: string | null
  shared_at: string | null
  version: string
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
  tax_mode: TaxMode | null
  reminded_at: string | null
  recurring_id: number | null
  period: string | null
  share_token: string | null
  shared_at: string | null
  tax_invoice_issued_on: string | null
  pending_claim: PaymentClaim | null
  is_installment: boolean
}

export type PaymentClaim = { id: number; payer_name: string; amount: number; paid_on: string; status: string; note: string | null; created_at: string; resolved_at: string | null }

export type Followup = {
  quote: Quote
  kind: 'no_reply' | 'expiring' | 'expired'
  days: number
  email: string
  subject: string
  body: string
}

export type Recurring = {
  id: number
  client: ClientBrief
  title: string
  amount: number
  tax_mode: TaxMode
  memo: string
  day_of_month: number
  due_days: number
  start_month: string
  end_month: string | null
  paused: boolean
  invoice_count: number
  last_period: string | null
  skipped_periods: string[]
}

export type RecurringDue = {
  recurring_id: number
  client: ClientBrief
  period: string
  title: string
  amount: number
  issue_date: string
  due_date: string
}

export type PublicInvoice = {
  number: string
  client: ClientBrief
  title: string
  amount: number
  paid_amount: number
  balance: number
  issue_date: string
  due_date: string
  status: InvoiceStatus
  tax_mode: TaxMode | null
  memo: string
  provider: Provider
  pending_claim: PaymentClaim | null
  last_dismissed: PaymentClaim | null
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

export type Preset = { id: number; description: string; unit_price: number }

export type ClientSummary = {
  client: Client
  quotes: Quote[]
  contracts: Contract[]
  invoices: Invoice[]
  invoiced: number
  received: number
  outstanding: number
  avg_days_to_pay: number | null
  avg_days_late: number | null
}

export type Reminder = {
  invoice: Invoice
  kind: 'overdue' | 'due_today' | 'due_soon'
  days: number
  email: string
  subject: string
  body: string
}

export type ContractTemplate = {
  template: string
  is_custom: boolean
  has_saved: boolean
  default: string
  placeholders: Record<string, string>
}

export type Provider = { name: string; business_number: string; phone: string; email: string; bank_account: string }

export type Activity = {
  kind: 'quote_accepted' | 'contract_signed' | 'change_requested' | 'payment_claimed'
  at: string
  by: string
  title: string
  client: ClientBrief
  quote_id: number | null
  contract_id: number | null
  invoice_id: number | null
  message: string | null
  claim_id: number | null
  claim_status: string | null
}

export type PublicQuote = Omit<Quote, 'id' | 'items' | 'invoiced_amount' | 'invoice_count' | 'share_token' | 'change_request' | 'change_requested_by'> & {
  items: QuoteItem[]
  provider: Provider
}

export type PublicContract = Omit<Contract, 'id' | 'quote_id' | 'share_token'> & { provider: Provider }
