import { useEffect, useState } from "react";

// The Career Companion intake (Session 9).
// The OpenRouter key lives only in this component's state: it is never written to
// localStorage, sessionStorage, cookies or the URL, and a page reload forgets it.
// It is sent only in the body of POST requests to our own backend.

async function postJson(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map((d) => d.msg).join("; ")
      : data.detail;
    throw new Error(detail || `Request failed (HTTP ${response.status}).`);
  }
  return data;
}

const muted = { color: "var(--muted)", fontSize: "0.9rem" };

export default function Coach() {
  const [models, setModels] = useState([]);
  const [model, setModel] = useState("");
  const [customModel, setCustomModel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [keyStatus, setKeyStatus] = useState(null);

  const [mode, setMode] = useState("resume");
  const [resumeText, setResumeText] = useState("");
  const [threadId, setThreadId] = useState(null);
  const [question, setQuestion] = useState(null);
  const [answer, setAnswer] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetch("/api/models")
      .then((r) => r.json())
      .then((config) => {
        setModels(config.models || []);
        setModel(config.default || "");
      })
      .catch(() => setError("Could not load the model list from the backend."));
  }, []);

  const chosenModel = customModel.trim() || model;
  const isOffline = chosenModel === "offline";

  function reset(nextMode = mode) {
    setMode(nextMode);
    setThreadId(null);
    setQuestion(null);
    setAnswer("");
    setResult(null);
    setError("");
  }

  async function run(body) {
    setBusy(true);
    setError("");
    try {
      const data = await postJson("/api/coach", { model: chosenModel, api_key: apiKey, ...body });
      setThreadId(data.thread_id);
      setQuestion(data.question);
      setResult(data);
      setAnswer("");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function testKey() {
    setKeyStatus({ message: "Checking…" });
    try {
      setKeyStatus(await postJson("/api/coach/test-key", { api_key: apiKey }));
    } catch (e) {
      setKeyStatus({ ok: false, message: e.message });
    }
  }

  const done = result && !question;

  return (
    <div className="page">
      <nav>
        <a href="/">← Home</a>
        <span>Career Companion</span>
      </nav>
      <h1>Career coach</h1>
      <p className="intro">Build your career profile from a resume or by answering six questions.</p>

      <h2>Model</h2>
      <label className="field">
        <span>Model</span>
        <select value={model} onChange={(e) => setModel(e.target.value)} disabled={!!customModel.trim()}>
          {models.map((m) => (
            <option key={m.id} value={m.id}>
              {m.label} · {m.tier}
            </option>
          ))}
        </select>
      </label>
      <label className="field">
        <span>Custom model id</span>
        <input
          type="text"
          value={customModel}
          onChange={(e) => setCustomModel(e.target.value)}
          placeholder="optional, e.g. mistralai/mistral-small"
          spellCheck={false}
        />
      </label>
      <p style={muted}>Using: <code>{chosenModel || "…"}</code></p>

      <label className="field">
        <span>OpenRouter API key</span>
        <input
          type="password"
          value={apiKey}
          onChange={(e) => {
            setApiKey(e.target.value);
            setKeyStatus(null);
          }}
          placeholder={isOffline ? "not needed for the offline model" : "sk-or-…"}
          autoComplete="off"
          spellCheck={false}
        />
      </label>
      <button onClick={testKey} disabled={!apiKey}>Test API key</button>
      {keyStatus && (
        <p style={{ ...muted, color: keyStatus.ok === false ? "var(--accent)" : "var(--muted)" }}>
          {keyStatus.message}
          {keyStatus.ok && keyStatus.limit_remaining != null && ` Credit left: ${keyStatus.limit_remaining}.`}
        </p>
      )}
      <p style={muted}>The key stays in this page's memory only; reloading the page forgets it.</p>

      <h2>Intake</h2>
      <div className="choice">
        <label>
          <input type="radio" checked={mode === "resume"} onChange={() => reset("resume")} /> Paste a resume
        </label>
        <label>
          <input type="radio" checked={mode === "questions"} onChange={() => reset("questions")} /> Answer questions
        </label>
      </div>

      {mode === "resume" && (
        <>
          <textarea
            rows={10}
            value={resumeText}
            onChange={(e) => setResumeText(e.target.value)}
            placeholder={"Paste your resume. For the offline model use lines like:\nName: Jamie Rivers\nCurrent role: Data Analyst\nYears experience: 6\nSkills: Python (advanced), SQL\nInterests: Mentoring\nTarget role: ML Engineer"}
          />
          <button onClick={() => run({ resume_text: resumeText })} disabled={busy || !resumeText.trim()}>
            {busy ? "Working…" : "Build profile"}
          </button>
        </>
      )}

      {mode === "questions" && !threadId && (
        <button onClick={() => run({})} disabled={busy}>{busy ? "Working…" : "Start the questions"}</button>
      )}

      {mode === "questions" && threadId && question && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            run({ thread_id: threadId, answer });
          }}
        >
          <p><strong>{question}</strong></p>
          <input type="text" value={answer} onChange={(e) => setAnswer(e.target.value)} autoFocus />
          <button type="submit" disabled={busy || !answer.trim()}>{busy ? "Working…" : "Send answer"}</button>
        </form>
      )}

      {error && <p style={{ color: "var(--accent)" }}>{error}</p>}

      {done && (
        <>
          <h2>Profile</h2>
          {result.errors?.length > 0 && (
            <ul style={{ color: "var(--accent)" }}>
              {result.errors.map((err, i) => <li key={i}>{err}</li>)}
            </ul>
          )}
          <pre className="json">{JSON.stringify(result.profile, null, 2)}</pre>
          <p style={muted}>Path: {result.path || "none"} · Thread: {result.thread_id}</p>
          <button onClick={() => reset()}>Start over</button>
        </>
      )}
    </div>
  );
}
