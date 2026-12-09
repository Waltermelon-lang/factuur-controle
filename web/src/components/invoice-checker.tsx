"use client";

import { useEffect, useMemo, useState } from "react";
import { CheckCircle2, CircleAlert, Plus, Trash2, XCircle } from "lucide-react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, api, looksLikeInvoice, type CheckResult, type Customer, type Example, type Invoice, type VatCategory } from "@/lib/api";
import { t, type Lang } from "@/lib/i18n";

const selectClass =
  "h-9 w-full rounded-md border border-input bg-transparent px-2 text-sm shadow-xs outline-none focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50";

const CATEGORIES: VatCategory[] = ["S", "Z", "E", "AE"];

export function InvoiceChecker() {
  const [lang, setLang] = useState<Lang>("nl");
  const s = t[lang];

  const [customers, setCustomers] = useState<Customer[]>([]);
  const [examples, setExamples] = useState<Example[]>([]);
  const [exampleId, setExampleId] = useState("");
  const [invoice, setInvoice] = useState<Invoice | null>(null);
  const [jsonText, setJsonText] = useState("");
  const [tab, setTab] = useState<string>("form");
  const [result, setResult] = useState<CheckResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Whether the server has a model at all; the checkbox can only switch it off for a check.
  const [serverAi, setServerAi] = useState<boolean | null>(null);
  const [aiOn, setAiOn] = useState(true);

  useEffect(() => {
    api.health().then((h) => setServerAi(h.llm_enabled)).catch(() => setServerAi(false));
    Promise.all([api.customers(lang), api.examples(lang)])
      .then(([c, e]) => {
        setCustomers(c);
        setExamples(e);
        if (e.length && !invoice) {
          setExampleId(e[0].id);
          setInvoice(structuredClone(e[0].invoice));
        }
        setError(null);
      })
      .catch((err) => setError(String(err)));
    // Load once; the language only changes labels, not this data.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const customer = useMemo(() => customers.find((c) => c.id === invoice?.customer_id), [customers, invoice]);

  function update(patch: Partial<Invoice>) {
    setInvoice((current) => (current ? { ...current, ...patch } : current));
  }

  function updateLine(index: number, patch: Partial<Invoice["lines"][number]>) {
    setInvoice((current) =>
      current ? { ...current, lines: current.lines.map((l, i) => (i === index ? { ...l, ...patch } : l)) } : current,
    );
  }

  function loadExample(id: string) {
    const example = examples.find((e) => e.id === id);
    if (!example) return;
    setExampleId(id);
    setInvoice(structuredClone(example.invoice));
    setJsonText(JSON.stringify(example.invoice, null, 2));
    setResult(null);
  }

  function chooseCustomer(id: string) {
    const c = customers.find((x) => x.id === id);
    if (!c || !invoice) return;
    update({ customer_id: c.id, buyer: { ...invoice.buyer, name: c.name, country: c.country } });
  }

  function switchTab(next: string) {
    if (next === "json" && invoice) setJsonText(JSON.stringify(invoice, null, 2));
    if (next === "form") {
      let parsed: unknown;
      try {
        parsed = JSON.parse(jsonText);
      } catch {
        setError(s.jsonError);
        return; // stay on the JSON tab, so the edits are not lost
      }
      if (!looksLikeInvoice(parsed)) {
        setError(s.jsonNotInvoice);
        return;
      }
      setInvoice(parsed);
      setError(null);
    }
    setTab(next);
  }

  function describe(err: unknown): string {
    if (err instanceof ApiError && err.status === 422) {
      const detail = (err.detail as { detail?: { loc: (string | number)[]; msg: string }[] })?.detail ?? [];
      return `${s.invalid} ${detail.map((d) => `${d.loc.slice(1).join(".")}: ${d.msg}`).join("; ")}`;
    }
    return String(err);
  }

  async function recalculateAmounts() {
    if (!invoice) return;
    setError(null);
    try {
      setInvoice(await api.recalculate(invoice, lang));
    } catch (err) {
      setError(describe(err));
    }
  }

  async function runCheck() {
    let body: unknown = invoice;
    if (tab === "json") {
      try {
        body = JSON.parse(jsonText);
      } catch {
        setError(s.jsonError);
        return;
      }
    }
    setBusy(true);
    setError(null);
    try {
      setResult(await api.check(body, lang, aiOn && serverAi === true));
    } catch (err) {
      setResult(null);
      setError(describe(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto max-w-7xl space-y-6 p-4 md:p-8">
      <header className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
        <div className="space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight">{s.title}</h1>
          <p className="max-w-3xl text-sm text-muted-foreground">{s.intro}</p>
        </div>
        <div className="flex gap-1" role="group" aria-label="Language">
          {(["nl", "en"] as const).map((l) => (
            <Button key={l} size="sm" variant={l === lang ? "default" : "outline"} onClick={() => setLang(l)}>
              {l.toUpperCase()}
            </Button>
          ))}
        </div>
      </header>

      {error && (
        <Alert variant="destructive">
          <CircleAlert />
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Card>
          <CardHeader className="flex flex-row items-end gap-3">
            <div className="flex-1 space-y-1.5">
              <Label htmlFor="example">{s.example}</Label>
              <select id="example" className={selectClass} value={exampleId} onChange={(e) => loadExample(e.target.value)}>
                {examples.map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.id}
                  </option>
                ))}
              </select>
            </div>
          </CardHeader>
          <CardContent>
            {invoice && (
              <Tabs value={tab} onValueChange={(v) => switchTab(String(v))}>
                <TabsList>
                  <TabsTrigger value="form">{s.form}</TabsTrigger>
                  <TabsTrigger value="json">{s.json}</TabsTrigger>
                </TabsList>

                <TabsContent value="form" className="space-y-5 pt-4">
                  <div className="grid gap-4 sm:grid-cols-2">
                    <Field label={s.customer} id="customer">
                      <select id="customer" className={selectClass} value={invoice.customer_id} onChange={(e) => chooseCustomer(e.target.value)}>
                        {customers.map((c) => (
                          <option key={c.id} value={c.id}>
                            {c.name} ({c.country})
                          </option>
                        ))}
                      </select>
                    </Field>
                    <Field
                      label={s.po}
                      id="po"
                      hint={customer?.po_required ? s.poRequired(customer.po_example ?? "") : s.poOptional}
                    >
                      <Input
                        id="po"
                        value={invoice.purchase_order_reference ?? ""}
                        onChange={(e) => update({ purchase_order_reference: e.target.value || null })}
                      />
                    </Field>
                    <Field label={s.invoiceNumber} id="number">
                      <Input id="number" value={invoice.invoice_number} onChange={(e) => update({ invoice_number: e.target.value })} />
                    </Field>
                    <Field label={s.issueDate} id="date">
                      <Input id="date" type="date" value={invoice.issue_date} onChange={(e) => update({ issue_date: e.target.value })} />
                    </Field>
                    <Field label={s.buyerVat} id="buyer-vat">
                      <Input
                        id="buyer-vat"
                        value={invoice.buyer.vat_id ?? ""}
                        onChange={(e) => update({ buyer: { ...invoice.buyer, vat_id: e.target.value || null } })}
                      />
                    </Field>
                    <Field label={s.exemption} id="exemption">
                      <Input
                        id="exemption"
                        value={invoice.vat_exemption_reason ?? ""}
                        onChange={(e) => update({ vat_exemption_reason: e.target.value || null })}
                      />
                    </Field>
                  </div>

                  <div className="space-y-2">
                    <h3 className="text-sm font-medium">{s.lines}</h3>
                    {invoice.lines.map((line, i) => (
                      <div key={i} className="grid grid-cols-12 items-end gap-2 rounded-md border p-2">
                        <Field label={s.description} id={`d${i}`} className="col-span-12">
                          <Input id={`d${i}`} value={line.description} onChange={(e) => updateLine(i, { description: e.target.value })} />
                        </Field>
                        <Field label={s.qty} id={`q${i}`} className="col-span-3 sm:col-span-2">
                          <Input id={`q${i}`} inputMode="decimal" value={line.quantity} onChange={(e) => updateLine(i, { quantity: e.target.value })} />
                        </Field>
                        <Field label={s.price} id={`p${i}`} className="col-span-4 sm:col-span-2">
                          <Input id={`p${i}`} inputMode="decimal" value={line.unit_price} onChange={(e) => updateLine(i, { unit_price: e.target.value })} />
                        </Field>
                        <Field label={s.lineTotal} id={`t${i}`} className="col-span-5 sm:col-span-3">
                          <Input id={`t${i}`} inputMode="decimal" value={line.line_total} onChange={(e) => updateLine(i, { line_total: e.target.value })} />
                        </Field>
                        <Field label={s.category} id={`c${i}`} className="col-span-4 sm:col-span-2">
                          <select
                            id={`c${i}`}
                            className={selectClass}
                            value={line.vat_category}
                            onChange={(e) => updateLine(i, { vat_category: e.target.value as VatCategory })}
                          >
                            {CATEGORIES.map((c) => (
                              <option key={c}>{c}</option>
                            ))}
                          </select>
                        </Field>
                        <Field label={s.rate} id={`r${i}`} className="col-span-4 sm:col-span-2">
                          <Input id={`r${i}`} inputMode="decimal" value={line.vat_rate} onChange={(e) => updateLine(i, { vat_rate: e.target.value })} />
                        </Field>
                        <div className="col-span-4 flex justify-end sm:col-span-1">
                          <Button
                            variant="ghost"
                            size="icon"
                            aria-label={s.remove}
                            disabled={invoice.lines.length === 1}
                            onClick={() => update({ lines: invoice.lines.filter((_, j) => j !== i) })}
                          >
                            <Trash2 />
                          </Button>
                        </div>
                      </div>
                    ))}
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() =>
                        update({
                          lines: [
                            ...invoice.lines,
                            { description: "", quantity: "1", unit_price: "0.00", line_total: "0.00", vat_category: "S", vat_rate: "21" },
                          ],
                        })
                      }
                    >
                      <Plus /> {s.addLine}
                    </Button>
                  </div>

                  <div className="grid gap-4 sm:grid-cols-3">
                    <Field label={s.subtotal} id="subtotal">
                      <Input id="subtotal" inputMode="decimal" value={invoice.subtotal} onChange={(e) => update({ subtotal: e.target.value })} />
                    </Field>
                    <Field label={s.vat} id="vat">
                      <Input id="vat" inputMode="decimal" value={invoice.vat_total} onChange={(e) => update({ vat_total: e.target.value })} />
                    </Field>
                    <Field label={s.total} id="total">
                      <Input id="total" inputMode="decimal" value={invoice.total} onChange={(e) => update({ total: e.target.value })} />
                    </Field>
                  </div>
                  <div className="flex items-center gap-3">
                    <Button variant="secondary" size="sm" onClick={recalculateAmounts}>
                      {s.recalc}
                    </Button>
                    <span className="text-xs text-muted-foreground">{s.recalcHint}</span>
                  </div>

                  <Field label={s.note} id="note">
                    <Textarea id="note" value={invoice.note ?? ""} onChange={(e) => update({ note: e.target.value || null })} />
                  </Field>
                </TabsContent>

                <TabsContent value="json" className="pt-4">
                  <Textarea
                    aria-label="Invoice JSON"
                    className="min-h-[28rem] font-mono text-xs"
                    value={jsonText}
                    onChange={(e) => setJsonText(e.target.value)}
                  />
                </TabsContent>
              </Tabs>
            )}
            <label className="mt-5 flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={aiOn && serverAi === true}
                disabled={serverAi !== true}
                onChange={(e) => setAiOn(e.target.checked)}
              />
              {s.aiStep}
              {serverAi === false && <span className="text-muted-foreground">({s.aiServerOff})</span>}
            </label>
            <Button className="mt-3 w-full" onClick={runCheck} disabled={busy || !invoice}>
              {busy ? s.checking : s.check}
            </Button>
          </CardContent>
        </Card>

        <ResultPanel result={result} lang={lang} />
      </div>
    </main>
  );
}

function Field({
  label,
  id,
  hint,
  className,
  children,
}: {
  label: string;
  id: string;
  hint?: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div className={`space-y-1.5 ${className ?? ""}`}>
      <Label htmlFor={id} className="text-xs">
        {label}
      </Label>
      {children}
      {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
    </div>
  );
}

function ResultPanel({ result, lang }: { result: CheckResult | null; lang: Lang }) {
  const s = t[lang];
  return (
    <Card className="h-fit lg:sticky lg:top-8" aria-live="polite">
      <CardHeader>
        <CardTitle>{s.result}</CardTitle>
        {!result && <CardDescription>{s.noResult}</CardDescription>}
      </CardHeader>
      {result && (
        <CardContent className="space-y-4">
          <div className="flex items-center gap-2" data-testid="verdict">
            {result.verdict === "approved" ? (
              <CheckCircle2 className="size-6 text-emerald-600" />
            ) : (
              <XCircle className="size-6 text-red-600" />
            )}
            <span className="text-lg font-semibold">{result.verdict === "approved" ? s.approved : s.rejected}</span>
          </div>
          <p className="text-sm">{result.summary}</p>

          {result.findings.length > 0 && (
            <ul className="space-y-2">
              {result.findings.map((f, i) => (
                <li key={i} className="rounded-md border p-3 text-sm">
                  <div className="mb-1 flex flex-wrap items-center gap-2">
                    <Badge variant={f.severity === "error" ? "destructive" : "secondary"}>{s.severity[f.severity]}</Badge>
                    <code className="text-xs text-muted-foreground">{f.code}</code>
                    <code className="text-xs text-muted-foreground">{f.field}</code>
                  </div>
                  {f.message}
                </li>
              ))}
            </ul>
          )}

          <div className="space-y-1 rounded-md bg-muted p-3 text-xs">
            <p className="font-medium">{s.sentToModel}</p>
            <p className="text-muted-foreground">{s.llmStatus[result.llm.status]}</p>
            {result.sent_to_model ? (
              <pre className="max-h-64 overflow-auto whitespace-pre-wrap">{JSON.stringify(result.sent_to_model, null, 2)}</pre>
            ) : (
              <p>{s.nothingSent}</p>
            )}
          </div>

          <details className="text-xs">
            <summary className="cursor-pointer text-muted-foreground">{s.raw}</summary>
            <pre className="mt-2 max-h-96 overflow-auto rounded-md bg-muted p-3">{JSON.stringify(result, null, 2)}</pre>
          </details>
        </CardContent>
      )}
    </Card>
  );
}
