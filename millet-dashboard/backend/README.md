# MilletTrace Backend

Backend API for the MilletTrace dashboard, built using Python and FastAPI.

## What It Does

- Connects the dashboard with Hyperledger Fabric.
- Validates batch events before submission.
- Retrieves batch details and transaction history.
- Tracks backend submission records.
- Maintains a local SQLite index.

## Technology Stack

Python, FastAPI, SQLite, Hyperledger Fabric.

## Setup

```bash
cd millet-dashboard/backend

python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

Configure the environment variables if required.

## Run

```bash
uvicorn app.api:make_app --factory --port 8000
```

The backend runs at `http://localhost:8000`.

## Run Tests

```bash
python3 -m unittest discover -s tests -v
```

**Note:** The backend requires a running Fabric network for live blockchain operations.