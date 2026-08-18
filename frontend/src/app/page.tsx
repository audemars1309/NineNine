import { LandingPipeline } from "@/components/landing-pipeline";
import { LinkButton, Wordmark } from "@/components/ui";
import { TopNav } from "@/components/top-nav";

/**
 * Landing page. Phase 1 ships the premium hero + concept sections as a clean
 * shell. The interactive 3D pipeline (Phase 10) mounts into the hero visual slot.
 */

const PIPELINE_STAGES = [
  "Semantic Cache",
  "Query Analyzer",
  "Hybrid Retrieval",
  "Reranker",
  "Context Compressor",
  "Cost-Quality Router",
  "Grounding Validator",
];

const FEATURES: { title: string; body: string }[] = [
  {
    title: "Semantic caching",
    body: "Repeated and near-duplicate questions resolve from cache instead of paying for another LLM call.",
  },
  {
    title: "Adaptive retrieval",
    body: "Retrieval depth flexes with query complexity and evidence confidence — not a fixed Top-K.",
  },
  {
    title: "Cost-quality routing",
    body: "Each query is answered by the cheapest model expected to meet the quality and grounding threshold.",
  },
  {
    title: "Grounding verification",
    body: "Answers are checked against retrieved evidence; weak grounding triggers escalation, never a hallucination.",
  },
  {
    title: "Context compression",
    body: "Redundant context is trimmed before generation, cutting prompt tokens while preserving answer-critical detail.",
  },
  {
    title: "Real telemetry",
    body: "Every query records real cost, tokens, latency, and grounding — the dashboard shows what actually happened.",
  },
];

export default function LandingPage() {
  return (
    <>
      <TopNav />
      <main className="flex-1">
        {/* Hero */}
        <section className="mx-auto max-w-6xl px-5 pt-20 pb-16 text-center">
          <div className="mx-auto mb-6 inline-flex items-center gap-2 rounded-full border border-border bg-surface/60 px-3.5 py-1.5 text-xs text-muted">
            <span className="h-1.5 w-1.5 rounded-full bg-success" />
            Intelligent cost-aware RAG framework
          </div>
          <h1 className="text-5xl font-semibold tracking-tight sm:text-7xl">
            <Wordmark />
          </h1>
          <p className="mx-auto mt-5 max-w-2xl text-2xl font-medium sm:text-3xl">
            <span className="gradient-text">Optimize Every AI Query.</span>
          </p>
          <p className="mx-auto mt-5 max-w-2xl text-base leading-relaxed text-muted">
            NineNine dynamically selects the right retrieval strategy, context, and
            language model for every query — minimizing cost and tokens while holding a
            defined quality and grounding threshold.
          </p>
          <div className="mt-8 flex items-center justify-center gap-3">
            <LinkButton href="/register">Launch the app</LinkButton>
            <LinkButton href="/login" variant="ghost">
              Sign in
            </LinkButton>
          </div>

          {/* Interactive 3D architecture preview (live, event-driven version in-app). */}
          <div className="glow-ring mt-16 rounded-2xl p-1">
            <div className="glass overflow-hidden rounded-xl">
              <div className="flex items-center justify-between px-4 pt-3 text-xs uppercase tracking-widest text-faint">
                <span>Per-query execution pipeline</span>
                <span className="hidden sm:inline">drag to orbit</span>
              </div>
              <LandingPipeline />
              <div className="flex flex-wrap items-center justify-center gap-1.5 px-4 pb-4 text-xs">
                {PIPELINE_STAGES.map((stage) => (
                  <span key={stage} className="rounded border border-border bg-surface px-2 py-1 text-muted">
                    {stage}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* Features */}
        <section className="mx-auto max-w-6xl px-5 py-16">
          <h2 className="text-center text-2xl font-semibold tracking-tight">
            An optimization layer around RAG — not just another chatbot
          </h2>
          <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((f) => (
              <div
                key={f.title}
                className="glass rounded-2xl p-6 transition-colors hover:border-border-strong"
              >
                <h3 className="text-base font-medium">{f.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-muted">{f.body}</p>
              </div>
            ))}
          </div>
        </section>

        {/* Concept */}
        <section className="mx-auto max-w-4xl px-5 py-16 text-center">
          <h2 className="text-2xl font-semibold tracking-tight">
            Minimize cost, subject to quality
          </h2>
          <p className="mx-auto mt-4 max-w-2xl text-muted">
            The objective is deliberately constrained: reduce the monetary and
            computational cost of answering a query <em>without</em> dropping below a
            required grounding and quality threshold. Cost is never optimized at the
            expense of correctness.
          </p>
          <div className="mt-8">
            <LinkButton href="/register">Get started</LinkButton>
          </div>
        </section>
      </main>

      <footer className="border-t border-border/60 py-8 text-center text-sm text-faint">
        <Wordmark className="text-muted" /> · Intelligent cost-aware RAG framework
      </footer>
    </>
  );
}
