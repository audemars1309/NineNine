# NineNine — Evaluation Methodology

## Hypothesis

> Intelligent query-level optimization can reduce LLM cost and token consumption
> while maintaining acceptable answer quality and grounding, compared with
> conventional LLM and RAG pipelines.

The Evaluation Lab measures this directly. It never asserts a result — every
number comes from an actual run.

## Systems compared

| System | Configuration |
|---|---|
| **Direct LLM** (baseline) | Most capable model, no retrieval, no optimizations |
| **Standard RAG** (baseline) | Fixed retrieval, mid model, no cache/adaptive/compression/routing/verification |
| **Full NineNine** | Cache + adaptive retrieval + compression + cost-quality routing + grounding + escalation |
| **Single model** | Full pipeline forced to one specific model (cross-model comparison) |

Ablations isolate each component's contribution:

`Standard RAG` → `+ Cache` → `+ Adaptive Retrieval` → `+ Compression` →
`+ Model Routing` → `+ Verification` → `Full NineNine`.

Each variant runs the **same** orchestrator with different `PipelineOptions`, so
differences reflect the component under test — not a re-implementation.

## Benchmarks

Built-in question sets span the required categories: simple-factual, multi-hop,
multi-document, ambiguous, unanswerable, contradictory, long-context, and
repeated/semantically-similar. Benchmarks run against any knowledge base.

## Metrics

Measured per question and aggregated per run:

- cost (USD), baseline cost, savings
- prompt / completion / total tokens
- latency (ms)
- **grounding score** (fraction of answer sentences supported by retrieved context)
- **citation coverage** (fraction of citations that reference valid sources)
- retrieval confidence
- cache-hit rate
- escalation rate

### On answer accuracy

Automated answer **accuracy** requires labeled ground-truth answers, which the
built-in benchmarks do not provide. Accuracy is therefore reported as
**unavailable** (`null`) rather than invented. **Grounding** is used as the
quality proxy, and **hallucination** is surfaced via grounding failures /
unsupported claims. To measure accuracy, supply a labeled dataset.

## How savings are attributed

The cost engine decomposes each query's saving vs. the naive baseline (most
capable model + full uncompressed context) into: semantic cache, adaptive
retrieval, context compression, cheaper-model selection, and local execution. The
components sum to the total saving by construction.

## Reproducing

1. Create a knowledge base and upload documents.
2. Open the Evaluation Lab, choose a benchmark, and run `direct_llm`,
   `standard_rag`, the ablations, and `full_ninenine`.
3. Compare the runs table and the 3D cost·quality·latency plot.

Results depend on the configured models, pricing, and documents. With the
offline `fake` providers the pipeline is exercised end-to-end but answer quality
is not meaningful; use real OpenAI (and/or a local model) for representative
numbers.
