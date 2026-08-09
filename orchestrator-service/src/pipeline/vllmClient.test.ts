import { afterEach, describe, expect, it, vi } from "vitest";
import { streamLlmResponse } from "./vllmClient";
import type { ChatMessage } from "../types/session";

function sseResponse(rawChunks: string[], status = 200): Response {
    const encoder = new TextEncoder();
    const stream = new ReadableStream<Uint8Array>({
        start(controller) {
            for (const chunk of rawChunks) {
                controller.enqueue(encoder.encode(chunk));
            }
            controller.close();
        },
    });
    return new Response(stream, { status });
}

const messages: ChatMessage[] = [{ role: "user", content: "hi" }];

async function collect(gen: AsyncGenerator<string>): Promise<string[]> {
    const out: string[] = [];
    for await (const token of gen) out.push(token);
    return out;
}

describe("streamLlmResponse", () => {
    afterEach(() => {
        vi.unstubAllGlobals();
    });

    it("yields token deltas parsed out of SSE 'data:' lines", async () => {
        const body =
            'data: {"choices":[{"delta":{"content":"Hel"}}]}\n\n' +
            'data: {"choices":[{"delta":{"content":"lo"}}]}\n\n' +
            "data: [DONE]\n\n";
        vi.stubGlobal("fetch", vi.fn().mockResolvedValue(sseResponse([body])));

        const out = await collect(streamLlmResponse(messages));
        expect(out).toEqual(["Hel", "lo"]);
    });

    it("reassembles an SSE line that arrives split across two stream reads", async () => {
        vi.stubGlobal(
            "fetch",
            vi.fn().mockResolvedValue(
                sseResponse([
                    'data: {"choices":[{"delta":{"content":"par',
                    'tial"}}]}\n\ndata: [DONE]\n\n',
                ])
            )
        );

        const out = await collect(streamLlmResponse(messages));
        expect(out).toEqual(["partial"]);
    });

    it("skips comment lines and malformed JSON payloads without throwing", async () => {
        const body =
            ": keep-alive\n\n" +
            "data: not-json\n\n" +
            'data: {"choices":[{"delta":{"content":"ok"}}]}\n\n' +
            "data: [DONE]\n\n";
        vi.stubGlobal("fetch", vi.fn().mockResolvedValue(sseResponse([body])));

        const out = await collect(streamLlmResponse(messages));
        expect(out).toEqual(["ok"]);
    });

    it("stops at [DONE] even if more chunks would follow", async () => {
        const body =
            'data: {"choices":[{"delta":{"content":"a"}}]}\n\n' +
            "data: [DONE]\n\n" +
            'data: {"choices":[{"delta":{"content":"never seen"}}]}\n\n';
        vi.stubGlobal("fetch", vi.fn().mockResolvedValue(sseResponse([body])));

        const out = await collect(streamLlmResponse(messages));
        expect(out).toEqual(["a"]);
    });

    it("throws with the response body when the request fails", async () => {
        vi.stubGlobal(
            "fetch",
            vi.fn().mockResolvedValue(new Response("bad request", { status: 400 }))
        );

        await expect(collect(streamLlmResponse(messages))).rejects.toThrow(/400/);
    });
});
