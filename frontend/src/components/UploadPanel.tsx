import { useState } from "react";
import { uploadDocument } from "../api";
import type { DocumentCategory } from "../types";

export function UploadPanel({
  categories,
  onUploaded,
}: {
  categories: { value: DocumentCategory; label: string }[];
  onUploaded: () => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState<DocumentCategory>("manual");
  const [department, setDepartment] = useState("");
  const [tags, setTags] = useState("");
  const [drag, setDrag] = useState(false);
  const [status, setStatus] = useState("");
  const [uploading, setUploading] = useState(false);

  const onFile = (f: File) => {
    const ext = f.name.split(".").pop()?.toLowerCase();
    if (ext === "doc") {
      setStatus("Legacy .doc not supported — save as .docx or PDF.");
      setFile(null);
      return;
    }
    setStatus("");
    setFile(f);
    if (!title) setTitle(f.name.replace(/\.[^.]+$/, ""));
  };

  const submit = async () => {
    if (!file) return;
    setUploading(true);
    setStatus("Indexing document & generating training insights…");
    try {
      await uploadDocument(file, {
        title: title || undefined,
        category,
        department: department || undefined,
        tags: tags || undefined,
      });
      setStatus("Document indexed. Suggested questions are ready in chat.");
      onUploaded();
    } catch (e) {
      setStatus(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="panel">
      <div
        className={`dropzone ${drag ? "drag" : ""}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDrag(true);
        }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDrag(false);
          const f = e.dataTransfer.files[0];
          if (f) onFile(f);
        }}
        onClick={() => document.getElementById("file-input")?.click()}
      >
        <input
          id="file-input"
          type="file"
          hidden
          accept=".pdf,.docx,.txt,.md"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) onFile(f);
          }}
        />
        {file ? (
          <p>
            <strong>{file.name}</strong> ({(file.size / 1024).toFixed(1)} KB)
          </p>
        ) : (
          <p>Drop PDF, DOCX, TXT, or MD here</p>
        )}
      </div>
      <div className="form-group">
        <label>Title</label>
        <input value={title} onChange={(e) => setTitle(e.target.value)} />
      </div>
      <div className="form-group">
        <label>Category</label>
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value as DocumentCategory)}
        >
          {categories.map((c) => (
            <option key={c.value} value={c.value}>
              {c.label}
            </option>
          ))}
        </select>
      </div>
      <div className="form-group">
        <label>Department</label>
        <input value={department} onChange={(e) => setDepartment(e.target.value)} />
      </div>
      <button className="btn btn-primary" disabled={!file || uploading} onClick={submit}>
        {uploading ? "Processing…" : "Upload & index"}
      </button>
      {status && <p className="status-text">{status}</p>}
    </div>
  );
}
