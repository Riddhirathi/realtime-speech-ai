import { describe, expect, it } from "vitest";
import { computeRms } from "./energy";

function pcm16From(samples: number[]): Buffer {
    const buf = Buffer.alloc(samples.length * 2);
    samples.forEach((s, i) => buf.writeInt16LE(s, i * 2));
    return buf;
}

describe("computeRms", () => {
    it("returns 0 for silence", () => {
        const frame = pcm16From([0, 0, 0, 0]);
        expect(computeRms(frame)).toBe(0);
    });

    it("returns 0 for an empty buffer", () => {
        expect(computeRms(Buffer.alloc(0))).toBe(0);
    });

    it("returns the constant amplitude for a uniform tone", () => {
        const frame = pcm16From([1000, -1000, 1000, -1000]);
        expect(computeRms(frame)).toBeCloseTo(1000, 5);
    });

    it("computes RMS correctly for mixed-amplitude samples", () => {
        // RMS of [3, 4] scaled: sqrt((3^2 + 4^2) / 2) = sqrt(12.5) ≈ 3.5355
        const frame = pcm16From([3, 4]);
        expect(computeRms(frame)).toBeCloseTo(Math.sqrt(12.5), 5);
    });

    it("ignores a trailing odd byte that doesn't form a full sample", () => {
        const full = pcm16From([1000, -1000]);
        const withOddByte = Buffer.concat([full, Buffer.from([0x7f])]);
        expect(computeRms(withOddByte)).toBeCloseTo(1000, 5);
    });

    it("scales with signal amplitude (louder frame -> higher RMS)", () => {
        const quiet = computeRms(pcm16From([50, -50, 50, -50]));
        const loud = computeRms(pcm16From([5000, -5000, 5000, -5000]));
        expect(loud).toBeGreaterThan(quiet);
    });
});
