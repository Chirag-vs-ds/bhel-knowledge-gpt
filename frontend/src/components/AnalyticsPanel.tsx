import type { AnalyticsDashboard, DocumentInfo } from "../types";

export function AnalyticsPanel({
  data,
  documents,
}: {
  data: AnalyticsDashboard | null;
  documents: DocumentInfo[];
}) {
  if (!data) return <div className="panel">Loading analytics…</div>;

  const docMap = Object.fromEntries(documents.map((d) => [d.id, d.title]));

  return (
    <div className="panel analytics-panel">
      <div className="stat-grid">
        <div className="stat-card">
          <span className="stat-value">{data.total_queries}</span>
          <span className="stat-label">Total queries</span>
        </div>
        <div className="stat-card">
          <span className="stat-value">{data.total_voice_queries}</span>
          <span className="stat-label">Voice queries</span>
        </div>
        <div className="stat-card">
          <span className="stat-value">{data.total_text_queries}</span>
          <span className="stat-label">Text queries</span>
        </div>
        <div className="stat-card">
          <span className="stat-value">{data.english_queries}</span>
          <span className="stat-label">English</span>
        </div>
        <div className="stat-card">
          <span className="stat-value">{data.hinglish_queries}</span>
          <span className="stat-label">Hinglish</span>
        </div>
      </div>

      <div className="bar-chart">
        <h4>Language usage</h4>
        <div className="bar-row">
          <span>English</span>
          <div className="bar-track">
            <div
              className="bar-fill english"
              style={{
                width: `${(data.english_queries / Math.max(data.total_queries, 1)) * 100}%`,
              }}
            />
          </div>
        </div>
        <div className="bar-row">
          <span>Hinglish</span>
          <div className="bar-track">
            <div
              className="bar-fill hinglish"
              style={{
                width: `${(data.hinglish_queries / Math.max(data.total_queries, 1)) * 100}%`,
              }}
            />
          </div>
        </div>
      </div>

      <h4>Most asked questions</h4>
      <ul className="analytics-list">
        {data.most_asked_questions.map((q) => (
          <li key={q.question}>
            {q.question} <em>({q.count}×)</em>
          </li>
        ))}
      </ul>

      <h4>Most accessed documents</h4>
      <ul className="analytics-list">
        {data.most_accessed_documents.map((d) => (
          <li key={d.document_id}>
            {docMap[d.document_id] || d.document_id} <em>({d.count}×)</em>
          </li>
        ))}
      </ul>
    </div>
  );
}
