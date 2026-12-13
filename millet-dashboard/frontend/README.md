# MilletTrace Dashboard

A web-based dashboard for viewing millet batch information and supply-chain history.

## Features

- Overview of registered batches.
- Batch search and filtering.
- Batch details and traceability history.
- Processing and quality information.
- Blockchain transaction records.
- Data visualisation.

## Technology Stack

React, Vite, Tailwind CSS, Recharts and JavaScript.

## Setup

```bash
cd millet-dashboard/frontend

npm install
cp .env.example .env
```

Configure `VITE_API_BASE_URL` in `.env` if required.

## Run

```bash
npm run dev
```

Open `http://localhost:5173`.

## Other Commands

```bash
npm test
npm run build
npm run preview
```

**Note:** The dashboard currently provides read-only access to the available backend data.