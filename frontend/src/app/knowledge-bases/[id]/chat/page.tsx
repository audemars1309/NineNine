"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { ChatMessageBubble, type ChatMessageView } from "@/components/chat-message";
import { PipelinePanel } from "@/components/pipeline/PipelinePanel";
import { TopNav } from "@/components/top-nav";
import {
  api,
  ApiError,
  streamQuery,
  type Analysis,
  type Conversation,
  type StreamEvent,
} from "@/lib/api";
import { useRequireAuth } from "@/lib/use-require-auth";

export default function ChatPage() {
  const { user, loading } = useRequireAuth();
  const params = useParams();
  const kbId = Array.isArray(params.id) ? params.id[0] : (params.id as string);

  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessageView[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [events, setEvents] = useState<StreamEvent[]>([]);
  const [showPipeline, setShowPipeline] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  // Initial load: conversations for this KB.
  useEffect(() => {
    if (!user) return;
    let active = true;
    api
      .listConversations(kbId)
      .then((list) => {
        if (!active) return;
        setConversations(list);
        if (list.length) setActiveId(list[0].id);
      })
      .catch((err) => active && setError(err instanceof ApiError ? err.message : "Failed to load."));
    return () => {
      active = false;
    };
  }, [user, kbId]);

  // Load messages when the active conversation changes.
  useEffect(() => {
    if (!activeId) return;
    let active = true;
    api.getConversation(activeId).then(
      (detail) =>
        active &&
        setMessages(
          detail.messages.map((m) => ({ role: m.role, content: m.content, analysis: m.analysis })),
        ),
    );
    return () => {
      active = false;
    };
  }, [activeId]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function newConversation() {
    const conv = await api.createConversation(kbId);
    setConversations((prev) => [conv, ...prev]);
    setActiveId(conv.id);
    setMessages([]);
  }

  function patchLastAssistant(fn: (m: ChatMessageView) => ChatMessageView) {
    setMessages((prev) => {
      const copy = [...prev];
      for (let i = copy.length - 1; i >= 0; i--) {
        if (copy[i].role === "assistant") {
          copy[i] = fn(copy[i]);
          break;
        }
      }
      return copy;
    });
  }

  function replay(analysis: Analysis) {
    const trace = analysis.trace ?? [];
    if (!trace.length) return;
    setShowPipeline(true);
    setEvents([]);
    let i = 0;
    const play = () => {
      if (i >= trace.length) {
        setEvents((prev) => [...prev, { event_type: "final", answer: "", analysis }]);
        return;
      }
      const cur = trace[i];
      setEvents((prev) => [...prev, cur as unknown as StreamEvent]);
      const delta = (trace[i + 1]?.elapsed_ms ?? cur.elapsed_ms) - cur.elapsed_ms;
      i += 1;
      window.setTimeout(play, Math.min(500, Math.max(70, delta)));
    };
    play();
  }

  async function send() {
    const query = input.trim();
    if (!query || streaming) return;
    setError(null);
    setInput("");
    setEvents([]);

    let convId = activeId;
    if (!convId) {
      try {
        const conv = await api.createConversation(kbId);
        setConversations((prev) => [conv, ...prev]);
        setActiveId(conv.id);
        convId = conv.id;
      } catch {
        setError("Could not start a conversation.");
        return;
      }
    }

    setMessages((prev) => [
      ...prev,
      { role: "user", content: query },
      { role: "assistant", content: "", streaming: true },
    ]);
    setStreaming(true);

    try {
      await streamQuery(convId, query, (ev: StreamEvent) => {
        setEvents((prev) => [...prev, ev]);
        switch (ev.event_type) {
          case "token":
            patchLastAssistant((m) => ({ ...m, content: m.content + (ev as { text: string }).text }));
            break;
          case "reset":
            patchLastAssistant((m) => ({ ...m, content: "" }));
            break;
          case "final":
            patchLastAssistant((m) => ({
              ...m,
              content: (ev as { answer: string }).answer,
              analysis: (ev as { analysis: Analysis }).analysis,
            }));
            break;
          case "persisted":
            patchLastAssistant((m) => ({ ...m, streaming: false }));
            break;
          case "error":
            setError((ev as { message: string }).message);
            patchLastAssistant((m) => ({ ...m, streaming: false }));
            break;
        }
      });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The request failed.");
      patchLastAssistant((m) => ({ ...m, streaming: false }));
    } finally {
      setStreaming(false);
      // Safety net: always exit the per-message streaming state, even if a
      // terminal (final/persisted/error) event never arrived.
      patchLastAssistant((m) => ({ ...m, streaming: false }));
      // Refresh conversation list so a first-message title update appears.
      api.listConversations(kbId).then(setConversations).catch(() => {});
    }
  }

  if (loading || !user) {
    return (
      <>
        <TopNav />
        <main className="flex flex-1 items-center justify-center text-muted">Loading…</main>
      </>
    );
  }

  return (
    <>
      <TopNav />
      <main className="mx-auto flex w-full max-w-6xl flex-1 gap-4 px-4 py-6">
        {/* Sidebar */}
        <aside className="hidden w-60 shrink-0 flex-col md:flex">
          <Link href={`/knowledge-bases/${kbId}`} className="mb-3 text-sm text-faint hover:text-muted">
            ← Knowledge base
          </Link>
          <button
            onClick={newConversation}
            className="mb-3 rounded-lg bg-accent px-3 py-2 text-sm font-medium text-white hover:brightness-110"
          >
            + New conversation
          </button>
          <div className="flex-1 space-y-1 overflow-y-auto">
            {conversations.map((c) => (
              <button
                key={c.id}
                onClick={() => setActiveId(c.id)}
                className={`block w-full truncate rounded-lg px-3 py-2 text-left text-sm transition-colors ${
                  c.id === activeId
                    ? "bg-surface-raised text-foreground"
                    : "text-muted hover:bg-surface/60"
                }`}
              >
                {c.title}
              </button>
            ))}
          </div>
        </aside>

        {/* Thread */}
        <section className="flex min-w-0 flex-1 flex-col">
          {/* Live 3D execution pipeline (driven by real backend events) */}
          <div className="mb-4">
            <div className="mb-2 flex items-center justify-between">
              <span className="text-xs uppercase tracking-wide text-faint">Live execution pipeline</span>
              <button
                onClick={() => setShowPipeline((s) => !s)}
                className="text-xs text-muted hover:text-foreground"
              >
                {showPipeline ? "Hide" : "Show"}
              </button>
            </div>
            {showPipeline && <PipelinePanel events={events} />}
          </div>

          <div className="flex-1 space-y-4 overflow-y-auto pb-4">
            {messages.length === 0 ? (
              <div className="flex h-40 items-center justify-center text-center text-muted">
                <div>
                  <p className="text-lg font-medium">Ask your documents anything</p>
                  <p className="mt-1 text-sm text-faint">
                    Every answer shows the real retrieval, routing, and cost behind it.
                  </p>
                </div>
              </div>
            ) : (
              messages.map((m, i) => (
                <ChatMessageBubble
                  key={i}
                  message={m}
                  onReplay={m.analysis ? () => replay(m.analysis!) : undefined}
                />
              ))
            )}
            <div ref={endRef} />
          </div>

          {error && (
            <div className="mb-2 rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-sm text-danger">
              {error}
            </div>
          )}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              send();
            }}
            className="flex gap-2 border-t border-border pt-3"
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about your documents…"
              disabled={streaming}
              className="flex-1 rounded-lg border border-border bg-surface px-3.5 py-2.5 text-sm text-foreground placeholder:text-faint focus:border-accent focus:outline-none disabled:opacity-60"
            />
            <button
              type="submit"
              disabled={streaming || !input.trim()}
              className="rounded-lg bg-accent px-4 py-2.5 text-sm font-medium text-white hover:brightness-110 disabled:opacity-50"
            >
              {streaming ? "…" : "Send"}
            </button>
          </form>
        </section>
      </main>
    </>
  );
}
