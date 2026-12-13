# MilletTrace

**Blockchain-Based Millet Supply Chain Traceability System**

MilletTrace is an academic project that combines millet production analysis with a blockchain-based system for tracking millet batches.

## Project Components

### 1. Millet Data Analysis
- Analysis of state-wise millet production data from 2000–01 to 2024–25.
- Covers Jowar, Bajra, Ragi and Small Millets.
- Studies changes in area, production and yield.

### 2. Blockchain Prototype
- Built using Hyperledger Fabric.
- Records millet batch registration, processing, transfers and quality events.
- Checks information before accepting records.
- Maintains batch history on the blockchain.

### 3. Web Dashboard
- React-based dashboard.
- Python FastAPI backend.
- Displays batch details, available history and quality information.

## Technology Stack

- Blockchain: Hyperledger Fabric
- Chaincode: JavaScript, Node.js
- Backend: Python, FastAPI
- Frontend: React, Vite
- Database: SQLite
- Data Analysis: Python

## Project Structure

- `millet-fabric-prototype/` — Blockchain implementation
- `millet-dashboard/` — Backend and frontend dashboard

## Current Status

A working academic prototype has been developed and tested locally. The dashboard displays registered batch records and separately labelled illustrative demo data.

## Future Scope

- Extend batch tracking across more supply-chain stages.
- Improve data verification and quality monitoring.
- Add QR-code-based batch identification.
- Improve dashboard features and data retrieval.
- Test with more batches and supply-chain scenarios.

---
Academic project | NIT Patna
