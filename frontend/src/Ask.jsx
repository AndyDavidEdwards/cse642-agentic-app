import { useEffect, useRef, useState } from "react";

const sessionId = crypto.randomUUID();

export default function Ask() {
  const [prompt, setPrompt] = useState("What does Andy offer, and how do I get started?");
  const [answer, setAnswer] = useState("");
  const [status, setStatus] = useState(null);
  const [sources, setSources] = useState([]);
  const source = useRef(null);

  useEffect(() => {
    fetch("/api/health").then((r) => r.json()).then(setStatus).catch(() => setStatus({ ok: false }));
  }, []);

  function ask() {
    source.current?.close();
    setAnswer("");
    setSources([]);
    const url = `/api/chat?session_id=${sessionId}&prompt=${encodeURIComponent(prompt)}`;
    const es = new EventSource(url);
    source.current = es;
    es.addEventListener("sources", (e) => setSources(JSON.parse(e.data)));
    es.addEventListener("token", (e) => setAnswer((a) => a + e.data));
    es.addEventListener("done", () => es.close());
    es.onerror = () => es.close();
  }

  return (
    <div className="page">
      <nav>
        <a href="/">← Home</a>
        <span>Assistant</span>
      </nav>
      <h1>Ask a question</h1>
      <textarea value={prompt} onChange={(e) => setPrompt(e.target.value)} rows={3} />
      <button onClick={ask}>Ask</button>
      <p style={{ whiteSpace: "pre-wrap" }}>{answer}</p>
      {answer && sources.length > 0 && (
        <p className="sources">
          From the site: {sources.map((s) => `${s.section} · ${s.title}`).join("  /  ")}
        </p>
      )}
      <p className="demo-link">
        Curious how agents are built? <a href="/coach">Try the career coach demo, built in LangGraph →</a>
      </p>
      {status && (
        <p style={{ color: "#5d6a6e", fontSize: "0.9rem" }}>
          Backend: {status.ok ? "connected" : "not reachable"} · Saved to database: {status.db ? "yes" : "no"} · Replies: {status.llm === "live" ? "from the model" : "sample (no API key)"} · Knowledge: {status.rag?.passages ?? 0} passages
        </p>
      )}
    </div>
  );
}
