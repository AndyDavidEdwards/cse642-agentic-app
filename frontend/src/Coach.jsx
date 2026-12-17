import { useEffect, useState } from "react";

// The Career Companion (CSE 642 Session 9), shown as a demo of an agent built in LangGraph.
// Visitors never enter an API key or pick a model: the backend uses its own key and one
// cheap model, and caps how often each visitor can call it.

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
    throw new Error(detail || `Something went wrong (HTTP ${response.status}).`);
  }
  return data;
}

// The nodes each path runs, as in backend/app/career/graph.py.
const ROUTES = {
  resume: ["route_intake", "extract_from_resume", "validate_profile"],
  conversation: ["route_intake", "extract_from_conversation", "validate_profile"],
};

const SAMPLE =
  "Jamie Rivers\nData Analyst at a logistics company, 6 years.\n" +
  "Skills: Python (advanced), SQL, Tableau (intermediate).\n" +
  "Enjoys mentoring junior analysts. Wants to move into ML engineering.";

export default function Coach() {
  const [info, setInfo] = useState(null);
  const [mode, setMode] = useState("resume");
  const [resumeText, setResumeText] = useState("");
  const [threadId, setThreadId] = useState(null);
  const [question, setQuestion] = useState(null);
  const [step, setStep] = useState(1);
  const [answer, setAnswer] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetch("/api/coach/info").then((r) => r.json()).then(setInfo).catch(() => setInfo(null));
  }, []);

  function reset(nextMode = mode) {
    setMode(nextMode);
    setThreadId(null);
    setQuestion(null);
    setStep(1);
    setAnswer("");
    setResult(null);
    setError("");
  }

  async function run(body) {
    setBusy(true);
    setError("");
    try {
      const data = await postJson("/api/coach", body);
      setThreadId(data.thread_id);
      setQuestion(data.question);
      setStep(data.step);
      setResult(data);
      setAnswer("");
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const done = result && !result.question;
  const profile = done ? result.profile : null;
  const total = info?.questions ?? 6;

  return (
    <div className="page">
      <nav>
        <a href="/">← Home</a>
        <span>Career Companion</span>
      </nav>
      <p className="eyebrow" style={{ marginTop: "6rem" }}>Demo · An agent built in LangGraph</p>
      <h1 style={{ marginTop: 0 }}>Career coach</h1>
      <p className="intro">
        Paste a resume or answer six questions, and a small LangGraph agent builds a structured
        career profile. I built it for CSE 642 to show how an agent routes, extracts and checks its own work.
      </p>

      <h2>How it works</h2>
      <ol className="steps">
        <li><span className="step-num">01</span><div><strong>Route</strong><p>A router sends a pasted resume straight to extraction, or asks the next question.</p></div></li>
        <li><span className="step-num">02</span><div><strong>Extract</strong><p>The model turns your words into a profile: role, years, skills, interests, target role.</p></div></li>
        <li><span className="step-num">03</span><div><strong>Validate</strong><p>Code, not the model, checks the result and tidies skills before you see it.</p></div></li>
      </ol>

      <h2>Try it</h2>
      <div className="choice">
        <label>
          <input type="radio" checked={mode === "resume"} onChange={() => reset("resume")} /> Paste a resume
        </label>
        <label>
          <input type="radio" checked={mode === "questions"} onChange={() => reset("questions")} /> Answer questions
        </label>
      </div>

      {mode === "resume" && !done && (
        <>
          <textarea
            rows={8}
            maxLength={12000}
            value={resumeText}
            onChange={(e) => setResumeText(e.target.value)}
            placeholder="Paste a resume or a few lines about someone's work…"
          />
          <div className="row">
            <button onClick={() => run({ resume_text: resumeText })} disabled={busy || !resumeText.trim()}>
              {busy ? "Working…" : "Build profile"}
            </button>
            <button className="ghost" onClick={() => setResumeText(SAMPLE)} disabled={busy}>Use a sample</button>
          </div>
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
          <p className="step-label">Question {step} of {total}</p>
          <p className="question">{question}</p>
          <input
            className="text"
            type="text"
            maxLength={500}
            value={answer}
            onChange={(e) => setAnswer(e.target.value)}
            autoFocus
          />
          <button type="submit" disabled={busy || !answer.trim()}>
            {busy ? "Working…" : step === total ? "Build profile" : "Next"}
          </button>
        </form>
      )}

      {error && <p className="pay-error">{error}</p>}

      {done && (
        <>
          <h2>Profile</h2>
          {result.errors?.length > 0 && (
            <ul className="pay-error">
              {result.errors.map((err, i) => <li key={i}>{err}</li>)}
            </ul>
          )}
          {profile && (
            <div className="profile">
              <div className="skill"><strong>Name</strong><span>{profile.name || "—"}</span></div>
              <div className="skill"><strong>Current role</strong><span>{profile.current_role || "—"}</span></div>
              <div className="skill"><strong>Experience</strong><span>{profile.years_experience} years</span></div>
              <div className="skill">
                <strong>Skills</strong>
                <span>{profile.skills.length ? profile.skills.map((s) => `${s.name} (${s.level})`).join(", ") : "—"}</span>
              </div>
              <div className="skill"><strong>Interests</strong><span>{profile.interests.join(", ") || "—"}</span></div>
              <div className="skill"><strong>Target role</strong><span>{profile.target_role || "—"}</span></div>
            </div>
          )}
          {ROUTES[result.path] && (
            <p className="sources">Path through the graph: START → {ROUTES[result.path].join(" → ")} → END</p>
          )}
          <button onClick={() => reset()}>Start over</button>
        </>
      )}

      <p className="fineprint">
        What you type is sent to an AI model{info?.live ? ` (${info.model})` : ""} to build the profile.
        It isn't saved to a database and is forgotten when the server restarts.
        {info && !info.live && " The model is offline right now, so it only reads lines like “Skills: Python”."}
      </p>
    </div>
  );
}
