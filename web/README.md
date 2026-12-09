# Demo UI

A thin Next.js client for the invoice-check API. It holds no business rules (ADR-0002).

```bash
# with the API running on :8000 (see the root README)
npm install
npm run dev      # http://localhost:3000; /api/* is proxied to http://localhost:8000
```

Set `API_ORIGIN` to proxy to another API (Docker Compose sets it to the API container).
