// Types mirror the API's OpenAPI contract (src/invoice_check/models.py). The UI holds no
// business rules: every check happens in the API; this file only talks to it.

export type VatCategory = "S" | "Z" | "E" | "AE";

export interface InvoiceLine {
  description: string;
  quantity: string;
  unit_price: string;
  line_total: string;
  vat_category: VatCategory;
  vat_rate: string;
}

export interface Party {
  name: string;
  vat_id: string | null;
  country: string;
}

export interface Invoice {
  invoice_number: string;
  issue_date: string;
  currency?: "EUR";
  customer_id: string;
  seller: Party;
  buyer: Party;
  purchase_order_reference: string | null;
  lines: InvoiceLine[];
  subtotal: string;
  vat_total: string;
  total: string;
  vat_exemption_reason?: string | null;
  note?: string | null;
}

export interface Customer {
  id: string;
  name: string;
  country: string;
  po_required: boolean;
  po_pattern: string | null;
  po_example: string | null;
}

export interface Finding {
  code: string;
  severity: "error" | "review";
  field: string;
  message: string;
  params: Record<string, unknown>;
  suggestion: string | null;
}

export interface CheckResult {
  check_id: string;
  verdict: "approved" | "rejected";
  summary: string;
  findings: Finding[];
  llm: { status: "disabled" | "not_needed" | "used" | "unavailable"; provider: string | null; model: string | null };
  sent_to_model: unknown;
  rule_set_version: string;
  duration_ms: number;
}

export interface Example {
  id: string;
  invoice: Invoice;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    public detail: unknown,
  ) {
    super(`API error ${status}`);
  }
}

function headers(lang: string): HeadersInit {
  return { "Content-Type": "application/json", "Accept-Language": lang };
}

async function call<T>(path: string, init: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  const body = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, body);
  return body as T;
}

export const api = {
  customers: (lang: string) => call<Customer[]>("/api/v1/customers", { headers: headers(lang) }),
  examples: (lang: string) => call<Example[]>("/api/v1/examples", { headers: headers(lang) }),
  health: () => call<{ llm_enabled: boolean }>("/api/health", { headers: headers("nl") }),
  // ai=false skips the model for this check; the server decides whether a model exists at all.
  check: (invoice: unknown, lang: string, ai: boolean) =>
    call<CheckResult>(`/api/v1/checks?lang=${lang}${ai ? "" : "&ai=false"}`, {
      method: "POST",
      headers: headers(lang),
      body: JSON.stringify(invoice),
    }),
  // The amount rules live only in the API; the form never computes amounts itself.
  recalculate: (invoice: Invoice, lang: string) =>
    call<Invoice>("/api/v1/invoices/recalculate", {
      method: "POST",
      headers: headers(lang),
      body: JSON.stringify(invoice),
    }),
};

// Enough structure for the form to render; the API validates the rest.
export function looksLikeInvoice(value: unknown): value is Invoice {
  const v = value as Partial<Invoice> | null;
  return !!v && typeof v === "object" && Array.isArray(v.lines) && !!v.seller && !!v.buyer;
}
