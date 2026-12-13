'use strict';

/*
 * Millet batch genealogy chaincode (Fabric 2.5, JavaScript).
 *
 * Every function takes ONE argument: a JSON string payload.
 *
 * Functions:
 *   RegisterBatch        {batchId, crop, origin, quantityKg, moisturePct, owner, timestamp}
 *   RecordTransformation {transformationId, operator, timestamp, inputIds[], outputs[], declaredLossDmKg}
 *   TransferBatch        {batchId, fromOwner, toOwner, timestamp}
 *   ReadBatch            {batchId}
 *   GetBatchHistory      {batchId}
 *
 * The chaincode re-checks the same invariants as the Python oracle
 * (oracle/oracle.py), so a client that bypasses the oracle still cannot
 * commit an invalid event. REL_TOLERANCE must equal the oracle's default.
 *
 * Timestamps come from the caller's payload, not from the peer clock, so the
 * simulation of every endorsing peer produces identical write sets.
 */

const { Contract } = require('fabric-contract-api');

const BATCH_PREFIX = 'BATCH:';
const TX_PREFIX = 'TRANSFORMATION:';
const REL_TOLERANCE = 0.02; // must match Oracle(rel_tolerance=0.02) in oracle/oracle.py
const MAX_MOISTURE_JUMP_PP = 5.0; // must match Oracle(max_moisture_jump_pp=5.0) in oracle/oracle.py
const QUALITY_INDEX = 'quality'; // composite-key type for quality events, keyed by (batchId, eventId)

function batchKey(id) { return BATCH_PREFIX + id; }
function txKey(id) { return TX_PREFIX + id; }

function parsePayload(raw) {
    try {
        return JSON.parse(raw);
    } catch (e) {
        throw new Error(`payload is not valid JSON: ${e.message}`);
    }
}

function requireString(obj, field) {
    if (typeof obj[field] !== 'string' || obj[field].length === 0) {
        throw new Error(`${field} must be a non-empty string`);
    }
}

function requirePositive(obj, field) {
    if (typeof obj[field] !== 'number' || !(obj[field] > 0)) {
        throw new Error(`${field} must be a positive number`);
    }
}

function requireMoisture(value, label) {
    if (typeof value !== 'number' || !(value >= 0 && value < 100)) {
        throw new Error(`${label} must be a number in [0, 100)`);
    }
}

function dryMatterKg(quantityKg, moisturePct) {
    return quantityKg * (1 - moisturePct / 100);
}

class MilletContract extends Contract {

    constructor() {
        super('org.millet.genealogy');
    }

    async getBatch(ctx, batchId) {
        const raw = await ctx.stub.getState(batchKey(batchId));
        if (!raw || raw.length === 0) {
            return null;
        }
        return JSON.parse(raw.toString('utf8'));
    }

    async putBatch(ctx, batch) {
        await ctx.stub.putState(batchKey(batch.batchId), Buffer.from(JSON.stringify(batch)));
    }

    // ------------------------------------------------------------------
    async RegisterBatch(ctx, raw) {
        const p = parsePayload(raw);
        requireString(p, 'batchId');
        requireString(p, 'crop');
        requireString(p, 'origin');
        requireString(p, 'owner');
        requireString(p, 'timestamp');
        requirePositive(p, 'quantityKg');
        requireMoisture(p.moisturePct, 'moisturePct');

        if (await this.getBatch(ctx, p.batchId)) {
            throw new Error(`batch ${p.batchId} already exists`);
        }

        const batch = {
            docType: 'batch',
            batchId: p.batchId,
            crop: p.crop,
            origin: p.origin,
            quantityKg: p.quantityKg,
            moisturePct: p.moisturePct,
            owner: p.owner,
            parentIds: [],
            consumed: false,
            createdAt: p.timestamp,
            lastEventAt: p.timestamp,
        };
        await this.putBatch(ctx, batch);
        return JSON.stringify(batch);
    }

    // ------------------------------------------------------------------
    async RecordTransformation(ctx, raw) {
        const p = parsePayload(raw);
        requireString(p, 'transformationId');
        requireString(p, 'operator');
        requireString(p, 'timestamp');

        if (!Array.isArray(p.inputIds) || p.inputIds.length === 0) {
            throw new Error('inputIds must be a non-empty array');
        }
        if (!Array.isArray(p.outputs) || p.outputs.length === 0) {
            throw new Error('outputs must be a non-empty array');
        }
        if (typeof p.declaredLossDmKg !== 'number' || p.declaredLossDmKg < 0) {
            throw new Error('declaredLossDmKg must be a non-negative number');
        }

        const existingTx = await ctx.stub.getState(txKey(p.transformationId));
        if (existingTx && existingTx.length > 0) {
            throw new Error(`transformation ${p.transformationId} already recorded`);
        }

        // ---- inputs: exist, unconsumed, unique, owned by operator
        const seen = new Set();
        const inputs = [];
        for (const id of p.inputIds) {
            if (seen.has(id)) {
                throw new Error(`input ${id} listed more than once`);
            }
            seen.add(id);
            const b = await this.getBatch(ctx, id);
            if (!b) {
                throw new Error(`input batch ${id} does not exist`);
            }
            if (b.consumed) {
                throw new Error(`input batch ${id} already consumed`);
            }
            if (b.owner !== p.operator) {
                throw new Error(`operator ${p.operator} is not current owner of ${id} (${b.owner})`);
            }
            if (Date.parse(p.timestamp) < Date.parse(b.lastEventAt)) {
                throw new Error(`event ${p.timestamp} precedes last event on ${id}`);
            }
            inputs.push(b);
        }

        // ---- outputs: well-formed, new ids, unique
        const outIds = new Set();
        for (const o of p.outputs) {
            requireString(o, 'batchId');
            requireString(o, 'owner');
            requirePositive(o, 'quantityKg');
            requireMoisture(o.moisturePct, `output ${o.batchId} moisturePct`);
            if (outIds.has(o.batchId) || (await this.getBatch(ctx, o.batchId))) {
                throw new Error(`output id ${o.batchId} already exists or is duplicated`);
            }
            outIds.add(o.batchId);
        }

        // ---- dry-matter mass balance (same rule as the Python oracle)
        let psi = 0;
        for (const b of inputs) {
            psi += dryMatterKg(b.quantityKg, b.moisturePct);
        }
        let outDm = 0;
        for (const o of p.outputs) {
            outDm += dryMatterKg(o.quantityKg, o.moisturePct);
        }
        const loss = p.declaredLossDmKg;
        if (loss > psi) {
            throw new Error(`declared loss ${loss} kg DM exceeds input dry matter ${psi.toFixed(3)} kg`);
        }
        const residual = psi - outDm - loss;
        const tol = REL_TOLERANCE * psi;
        if (Math.abs(residual) > tol) {
            throw new Error(
                `dry-matter residual ${residual.toFixed(3)} kg exceeds tolerance +/-${tol.toFixed(3)} kg ` +
                `(input DM ${psi.toFixed(3)} kg, output DM ${outDm.toFixed(3)} kg)`
            );
        }

        // ---- commit: consume inputs, create outputs, record the transformation
        for (const b of inputs) {
            b.consumed = true;
            b.lastEventAt = p.timestamp;
            await this.putBatch(ctx, b);
        }
        for (const o of p.outputs) {
            await this.putBatch(ctx, {
                docType: 'batch',
                batchId: o.batchId,
                crop: inputs[0].crop,
                origin: inputs[0].origin,
                quantityKg: o.quantityKg,
                moisturePct: o.moisturePct,
                owner: o.owner,
                parentIds: [...p.inputIds],
                consumed: false,
                createdAt: p.timestamp,
                lastEventAt: p.timestamp,
                transformationId: p.transformationId,
            });
        }

        const record = {
            docType: 'transformation',
            transformationId: p.transformationId,
            operator: p.operator,
            timestamp: p.timestamp,
            inputIds: [...p.inputIds],
            outputIds: [...outIds],
            declaredLossDmKg: loss,
        };
        await ctx.stub.putState(txKey(p.transformationId), Buffer.from(JSON.stringify(record)));
        return JSON.stringify(record);
    }

    // ------------------------------------------------------------------
    async TransferBatch(ctx, raw) {
        const p = parsePayload(raw);
        requireString(p, 'batchId');
        requireString(p, 'fromOwner');
        requireString(p, 'toOwner');
        requireString(p, 'timestamp');

        const b = await this.getBatch(ctx, p.batchId);
        if (!b) {
            throw new Error(`batch ${p.batchId} does not exist`);
        }
        if (b.consumed) {
            throw new Error(`batch ${p.batchId} already consumed`);
        }
        if (b.owner !== p.fromOwner) {
            throw new Error(`sender ${p.fromOwner} is not current owner (${b.owner})`);
        }
        if (Date.parse(p.timestamp) < Date.parse(b.lastEventAt)) {
            throw new Error(`event ${p.timestamp} precedes last event on ${p.batchId}`);
        }

        b.owner = p.toOwner;
        b.lastEventAt = p.timestamp;
        await this.putBatch(ctx, b);
        return JSON.stringify(b);
    }

    // ------------------------------------------------------------------
    async ReadBatch(ctx, raw) {
        const p = parsePayload(raw);
        requireString(p, 'batchId');
        const b = await this.getBatch(ctx, p.batchId);
        if (!b) {
            throw new Error(`batch ${p.batchId} does not exist`);
        }
        return JSON.stringify(b);
    }

    // ------------------------------------------------------------------
    // Returns every committed version of a batch record, oldest first, with the
    // transaction id that wrote it. Uses Fabric's native key history.
    async GetBatchHistory(ctx, raw) {
        const p = parsePayload(raw);
        requireString(p, 'batchId');

        const iterator = await ctx.stub.getHistoryForKey(batchKey(p.batchId));
        const versions = [];
        try {
            let res = await iterator.next();
            while (!res.done) {
                if (res.value && res.value.value && res.value.value.length > 0) {
                    versions.push({
                        txId: res.value.txId !== undefined ? res.value.txId : res.value.tx_id,
                        isDelete: res.value.isDelete !== undefined ? res.value.isDelete : res.value.is_delete,
                        state: JSON.parse(res.value.value.toString('utf8')),
                    });
                }
                res = await iterator.next();
            }
        } finally {
            await iterator.close();
        }
        return JSON.stringify({ batchId: p.batchId, versions });
    }

    // ------------------------------------------------------------------
    // Records one moisture measurement. The checks mirror oracle/oracle.py
    // (_check_quality): moisture range, previous value must match the ledger,
    // change arithmetic, MAX_MOISTURE_JUMP_PP, and timestamp order. An accepted
    // event updates the batch's moisture and is stored under a composite key so
    // it can be listed per batch.
    async RecordQualityEvent(ctx, raw) {
        const p = parsePayload(raw);
        requireString(p, 'eventId');
        requireString(p, 'batchId');
        requireString(p, 'timestamp');
        requireString(p, 'eventType');
        requireMoisture(p.previousMoisturePct, 'previousMoisturePct');
        requireMoisture(p.newMoisturePct, 'newMoisturePct');

        const b = await this.getBatch(ctx, p.batchId);
        if (!b) {
            throw new Error(`batch ${p.batchId} does not exist`);
        }
        if (b.consumed) {
            throw new Error(`batch ${p.batchId} already consumed`);
        }
        if (p.previousMoisturePct !== b.moisturePct) {
            throw new Error(
                `previousMoisturePct ${p.previousMoisturePct} does not match ledger value ${b.moisturePct}`
            );
        }
        const change = p.newMoisturePct - p.previousMoisturePct;
        if (typeof p.changePp !== 'number' || Math.abs(p.changePp - change) > 1e-9) {
            throw new Error(`changePp ${p.changePp} does not equal newMoisturePct - previousMoisturePct (${change})`);
        }
        if (Math.abs(change) > MAX_MOISTURE_JUMP_PP) {
            throw new Error(
                `moisture jump ${Math.abs(change).toFixed(2)} pp exceeds limit ${MAX_MOISTURE_JUMP_PP} pp`
            );
        }
        if (Date.parse(p.timestamp) < Date.parse(b.lastEventAt)) {
            throw new Error(`event ${p.timestamp} precedes last event on ${p.batchId}`);
        }

        const key = ctx.stub.createCompositeKey(QUALITY_INDEX, [p.batchId, p.eventId]);
        const existing = await ctx.stub.getState(key);
        if (existing && existing.length > 0) {
            throw new Error(`quality event ${p.eventId} already recorded for ${p.batchId}`);
        }

        const record = {
            docType: 'quality',
            eventId: p.eventId,
            batchId: p.batchId,
            previousMoisturePct: p.previousMoisturePct,
            newMoisturePct: p.newMoisturePct,
            changePp: change,
            timestamp: p.timestamp,
            eventType: p.eventType,
            verificationStatus: 'CHAINCODE_CHECKED',
        };
        b.moisturePct = p.newMoisturePct;
        b.lastEventAt = p.timestamp;
        await this.putBatch(ctx, b);
        await ctx.stub.putState(key, Buffer.from(JSON.stringify(record)));
        return JSON.stringify(record);
    }

    // ------------------------------------------------------------------
    // Lists the committed quality events for one batch, ordered by timestamp
    // then eventId.
    async GetQualityHistory(ctx, raw) {
        const p = parsePayload(raw);
        requireString(p, 'batchId');

        const iterator = await ctx.stub.getStateByPartialCompositeKey(QUALITY_INDEX, [p.batchId]);
        const events = [];
        try {
            let res = await iterator.next();
            while (!res.done) {
                if (res.value && res.value.value && res.value.value.length > 0) {
                    events.push(JSON.parse(res.value.value.toString('utf8')));
                }
                res = await iterator.next();
            }
        } finally {
            await iterator.close();
        }
        events.sort((a, b) => a.timestamp.localeCompare(b.timestamp) || a.eventId.localeCompare(b.eventId));
        return JSON.stringify({ batchId: p.batchId, events });
    }
}

module.exports.contracts = [MilletContract];
module.exports.MilletContract = MilletContract;
