# MilletTrace dashboard (frontend)

Read-only React dashboard for the MilletTrace backend. It has no write forms. Writes stay disabled in the backend by default.

## Run

```bash
# terminal 1: backend (from millet-dashboard/backend, with its venv)
uvicorn app.api:make_app --factory --port 8000

# terminal 2: frontend
cd millet-dashboard/frontend
cp .env.example .env     # VITE_API_BASE_URL=http://localhost:8000
npm install
npm run dev              # http://localhost:5173 (matches the backend CORS default)
```

Other scripts: `npm test` (Vitest, jsdom), `npm run build`, `npm run preview`.

## Stack
React 19, Vite 8, Tailwind 4, Recharts 3, lucide-react, react-router-dom 7. Tests use Vitest with Testing Library.

## Pages
- **Overview**: indexed, raw and processed counts; quantities; recovery state; scope text from the backend; quantity chart (indexed batches only); recent backend submissions.
- **Batches**: table of indexed batches with client-side search and type/status filters. Click a row to open its detail page.
- **Batch detail** (`/batches/:id`): ledger record, backend index row, traceability graph, version history (GetBatchHistory), quality events.
- **Ledger**: backend submission attempts and transaction IDs from GetBatchHistory. The existing validation and quality routes remain available directly.

The recovery state appears in a banner on every page.

## Endpoints used (all GET)
`/api/health`, `/api/overview`, `/api/batch-summaries`, `/api/batches/{id}`, `/api/batches/{id}/lineage`, `/api/transformations`, `/api/attempts`.

Configuration is in `src/api/client.js` (`VITE_API_BASE_URL`).

## Limits shown in the UI (not hidden)
- The chaincode has no query-all function, so the dashboard lists only batches the backend has indexed or recovered from the seed list. It is not a complete inventory.
- Descendants cannot be listed (no reverse-lookup query). The graph shows ancestors only.
- Declared loss is stored in `TRANSFORMATION:<id>`, which has no query function. The Oracle's full verdict cannot be replayed from the ledger. The validation page shows arithmetic on readable quantities and says so.
- Quality events and submissions appear only when they exist on the ledger or in the backend record. The dashboard creates no sample data.
- Frontend tests use backend-computed fixtures (`tests/fixtures/backend_live/`), which come from captured live Fabric responses. Browser-level testing against the running backend was not performed here.

## Tests
`npm test`: 3 files, 20 tests, all passing. They cover the API client's error mapping, the lineage layout, and every page rendered against the live fixtures. A test also checks that the UI issues only GET requests.

## Known issues
- `npm run build` writes to `dist/`. On the mounted project folder, the build failed here with `EPERM` when it tried to delete old files in `dist/`. It passed when the output went to a scratch directory. Remove the old `dist/` by hand before building in place.
- The main JS bundle is about 745 kB (219 kB gzipped). Recharts makes up most of it. Code-splitting is not done.
