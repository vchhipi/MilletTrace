# MilletTrace – Blockchain Prototype

This module implements blockchain-based tracking of millet batches using Hyperledger Fabric.

## Main Components

- **Python Oracle:** Validates batch events before submission.
- **JavaScript Chaincode:** Records batch registration, processing and quality events on the blockchain.
- **Fabric Network:** Stores batch information and transaction history.
- **Demo Script:** Demonstrates valid and invalid batch transactions.

## Technology Stack

Python, JavaScript, Node.js and Hyperledger Fabric 2.5.9.

## Implemented Features

- Batch registration.
- Batch transformation and merging.
- Batch transfer.
- Moisture quality tracking.
- Batch history retrieval.
- Validation of invalid transactions.

## Run Tests

```bash
python3 -m unittest discover -s tests -v
```

## Run Demo

Start the Fabric test network and chaincode first, then run:

```bash
python3 scripts/demo.py
```

## Testing Results

- 35 Python oracle tests passed.
- Valid transactions successfully committed to Fabric.
- Invalid transactions rejected by validation checks.
- Batch and quality histories retrieved successfully.

**Note:** This is a  academic prototype using a Hyperledger Fabric test network, not a production deployment.