"use client";

import { useRef, useState } from "react";

import { api, ApiError } from "@/lib/api";

const ACCEPTED = [".pdf", ".docx", ".txt"];

type UploadState =
  | { kind: "idle" }
  | { kind: "uploading"; filename: string }
  | { kind: "error"; message: string };

/**
 * Drag-and-drop / click uploader. Client-side extension check is UX-only; the
 * backend is authoritative. Upload shows an honest indeterminate state (the
 * browser fetch API exposes no reliable byte-progress here), and the resulting
 * document's processing status is polled and shown by the parent.
 */
export function DocumentUpload({ kbId, onUploaded }: { kbId: string; onUploaded: () => void }) {
  const [state, setState] = useState<UploadState>({ kind: "idle" });
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  async function uploadAll(files: FileList | File[]) {
    const list = Array.from(files);
    for (const file of list) {
      const ext = "." + (file.name.split(".").pop() ?? "").toLowerCase();
      if (!ACCEPTED.includes(ext)) {
        setState({
          kind: "error",
          message: `"${file.name}" is not a supported type (PDF, DOCX, TXT).`,
        });
        continue;
      }
      setState({ kind: "uploading", filename: file.name });
      try {
        await api.uploadDocument(kbId, file);
        onUploaded();
      } catch (err) {
        setState({
          kind: "error",
          message: err instanceof ApiError ? err.message : "Upload failed.",
        });
        continue;
      }
    }
    setState((s) => (s.kind === "uploading" ? { kind: "idle" } : s));
  }

  function onDrop(e: React.DragEvent) {
    e.preventDefault();
    setDragging(false);
    if (e.dataTransfer.files?.length) uploadAll(e.dataTransfer.files);
  }

  return (
    <div>
      <div
        role="button"
        tabIndex={0}
        onClick={() => inputRef.current?.click()}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") inputRef.current?.click();
        }}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={`glass flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-10 text-center transition-colors ${
          dragging ? "border-accent bg-accent/5" : "border-border hover:border-border-strong"
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          multiple
          accept=".pdf,.docx,.txt"
          className="hidden"
          onChange={(e) => {
            if (e.target.files?.length) uploadAll(e.target.files);
            e.target.value = "";
          }}
        />
        {state.kind === "uploading" ? (
          <p className="text-sm text-accent-2">Uploading “{state.filename}”…</p>
        ) : (
          <>
            <p className="text-sm font-medium">Drop files here, or click to browse</p>
            <p className="mt-1 text-xs text-faint">PDF, DOCX, or TXT</p>
          </>
        )}
      </div>
      {state.kind === "error" && (
        <p className="mt-3 rounded-lg border border-danger/40 bg-danger/10 px-3 py-2 text-sm text-danger">
          {state.message}
        </p>
      )}
    </div>
  );
}
