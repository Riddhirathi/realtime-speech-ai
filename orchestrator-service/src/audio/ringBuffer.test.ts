import { describe, expect, it } from "vitest";
import { RingBuffer } from "./ringBuffer";

describe("RingBuffer", () => {
    it("does not fire onFull until a frame is exactly filled", () => {
        const rb = new RingBuffer(10);
        const frames: Buffer[] = [];
        rb.append(Buffer.alloc(9, 1), (frame) => frames.push(frame));
        expect(frames).toHaveLength(0);
        expect(rb.filledBytes).toBe(9);
    });

    it("fires onFull exactly once a full frame accumulates", () => {
        const rb = new RingBuffer(10);
        const frames: Buffer[] = [];
        rb.append(Buffer.alloc(4, 1), (frame) => frames.push(frame));
        rb.append(Buffer.alloc(6, 2), (frame) => frames.push(frame));
        expect(frames).toHaveLength(1);
        expect(frames[0]).toEqual(Buffer.concat([Buffer.alloc(4, 1), Buffer.alloc(6, 2)]));
        expect(rb.filledBytes).toBe(0);
    });

    it("splits a single chunk spanning multiple frames into several onFull calls", () => {
        const rb = new RingBuffer(4);
        const frames: Buffer[] = [];
        rb.append(Buffer.from([1, 2, 3, 4, 5, 6, 7, 8, 9]), (frame) => frames.push(frame));
        expect(frames).toHaveLength(2);
        expect(frames[0]).toEqual(Buffer.from([1, 2, 3, 4]));
        expect(frames[1]).toEqual(Buffer.from([5, 6, 7, 8]));
        expect(rb.filledBytes).toBe(1); // the trailing byte `9` stays buffered
    });

    it("hands out an independent copy per frame, not a shared view", () => {
        const rb = new RingBuffer(2);
        const frames: Buffer[] = [];
        rb.append(Buffer.from([1, 2]), (frame) => frames.push(frame));
        rb.append(Buffer.from([3, 4]), (frame) => frames.push(frame));
        expect(frames[0]).toEqual(Buffer.from([1, 2]));
        expect(frames[1]).toEqual(Buffer.from([3, 4]));
    });

    it("clear() resets the offset without touching already-emitted frames", () => {
        const rb = new RingBuffer(4);
        rb.append(Buffer.from([1, 2, 3]), () => {});
        expect(rb.filledBytes).toBe(3);
        rb.clear();
        expect(rb.filledBytes).toBe(0);
    });
});
