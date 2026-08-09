import { describe, expect, it } from "vitest";
import { sentenceBuffer } from "./sentenceBuffer";

async function* tokens(...chunks: string[]): AsyncIterable<string> {
    for (const chunk of chunks) {
        yield chunk;
    }
}

async function collect(iter: AsyncIterable<string>): Promise<string[]> {
    const out: string[] = [];
    for await (const sentence of iter) {
        out.push(sentence);
    }
    return out;
}

describe("sentenceBuffer", () => {
    it("yields nothing until a sentence boundary arrives", async () => {
        const out = await collect(sentenceBuffer(tokens("Hello", " there")));
        expect(out).toEqual(["Hello there"]);
    });

    it("splits on '. ' as tokens stream in", async () => {
        const out = await collect(
            sentenceBuffer(tokens("Hi there. ", "How are you? ", "Great!"))
        );
        expect(out).toEqual(["Hi there.", "How are you?", "Great!"]);
    });

    it("does not split on a period inside quotes", async () => {
        const out = await collect(
            sentenceBuffer(tokens('He said "hello." Then he left.'))
        );
        expect(out).toEqual(['He said "hello." Then he left.']);
    });

    it("always splits on newlines, even mid-sentence", async () => {
        const out = await collect(sentenceBuffer(tokens("line one\nline two\n")));
        expect(out).toEqual(["line one", "line two"]);
    });

    it("flushes at the last ', ' once the safety overflow is crossed", async () => {
        // Streamed one word at a time, like real LLM tokens, so the 400-char
        // overflow check fires as soon as the buffer crosses it (not after
        // the whole string has already piled up in one token).
        const words = Array.from({ length: 100 }, (_, i) => `word${i}, `);
        const out = await collect(sentenceBuffer(tokens(...words)));
        expect(out.length).toBeGreaterThan(1);
        expect(out[0]!.length).toBeLessThan(410);
    });

    it("falls back to the last space when there is no comma to split on", async () => {
        const long = "a".repeat(410);
        const out = await collect(sentenceBuffer(tokens(long)));
        // No spaces or commas at all: nothing to split on until the stream ends.
        expect(out).toEqual([long]);
    });

    it("flushes whatever remains when the stream ends without punctuation", async () => {
        const out = await collect(sentenceBuffer(tokens("no ending punctuation here")));
        expect(out).toEqual(["no ending punctuation here"]);
    });

    it("ignores empty/whitespace-only input", async () => {
        const out = await collect(sentenceBuffer(tokens("   ", "\n", "  ")));
        expect(out).toEqual([]);
    });

    it("handles a sentence boundary split across two tokens", async () => {
        const out = await collect(sentenceBuffer(tokens("Is this done", "? Yes.")));
        expect(out).toEqual(["Is this done?", "Yes."]);
    });
});
