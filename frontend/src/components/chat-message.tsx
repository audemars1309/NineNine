"use client";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

import { NineNineAnalysis } from "@/components/nine-analysis";
import type { Analysis, Citation } from "@/lib/api";

export interface ChatMessageView {
  role: "user" | "assistant";
  content: string;
  analysis?: Analysis | null;
  streaming?: boolean;
}

function Sources({ citations }: { citations: Citation[] }) {
  if (!citations.length) return null;
  return (
    <div className="mt-3">
      <div className="mb-1.5 text-[10px] uppercase tracking-wide text-faint">Sources</div>
      <div className="flex flex-wrap gap-2">
        {citations.map((c) => (
          <div
            key={c.chunk_id}
            className="max-w-xs rounded-lg border border-border bg-surface/60 px-2.5 py-1.5 text-xs"
            title={c.snippet}
          >
            <span className="mr-1 font-mono text-accent-2">[{c.index}]</span>
            <span className="text-foreground">{c.filename}</span>
            {c.page_number != null && <span className="text-faint"> · p.{c.page_number}</span>}
          </div>
        ))}
      </div>
    </div>
  );
}

export function ChatMessageBubble({
  message,
  onReplay,
}: {
  message: ChatMessageView;
  onReplay?: () => void;
}) {
  const isUser = message.role === "user";
  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-2xl rounded-2xl rounded-br-sm bg-accent px-4 py-2.5 text-sm text-white">
          {message.content}
        </div>
      </div>
    );
  }

  return (
    <div className="flex justify-start">
      <div className="w-full max-w-3xl rounded-2xl rounded-bl-sm border border-border bg-surface/50 px-4 py-3">
        <div className="prose prose-invert prose-sm max-w-none text-sm leading-relaxed text-foreground">
          {message.content ? (
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content}</ReactMarkdown>
          ) : (
            <span className="text-faint">Thinking…</span>
          )}
          {message.streaming && message.content && (
            <span className="ml-0.5 inline-block h-4 w-1.5 animate-pulse bg-accent-2 align-middle" />
          )}
        </div>
        {message.analysis?.citations && <Sources citations={message.analysis.citations} />}
        {message.analysis && !message.streaming && (
          <>
            {onReplay && (
              <button
                onClick={onReplay}
                className="mt-3 mr-3 text-xs text-accent-2 hover:underline"
              >
                ▶ Replay in 3D
              </button>
            )}
            <NineNineAnalysis analysis={message.analysis} />
          </>
        )}
      </div>
    </div>
  );
}
