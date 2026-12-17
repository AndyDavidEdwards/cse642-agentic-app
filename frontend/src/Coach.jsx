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

// The graph from backend/app/career/graph.py, drawn top to bottom. `active` lights up the path
// the latest run took: "resume", "conversation", or "ask" (it asked the next question and stopped).
const LIT = {
  resume: ["start", "route", "resume", "validate", "end"],
  conversation: ["start", "route", "conversation", "validate", "end"],
  ask: ["start", "route", "ask", "end"],
};

function CoachGraph({ active }) {
  const lit = new Set(LIT[active] || []);
  const on = (...keys) => (keys.every((k) => lit.has(k)) ? " on" : "");
  return (
    <div className={`graph${active ? " has-path" : ""}`} aria-label="The LangGraph graph behind this demo">
      <p className={`g-node term${on("start")}`} style={{ gridColumn: "1 / 4", gridRow: 1 }}>START</p>
      <p className={`g-arr${on("start", "route")}`} style={{ gridColumn: "1 / 4", gridRow: 2 }}>↓</p>
      <p className={`g-node router${on("route")}`} style={{ gridColumn: "1 / 4", gridRow: 3 }}>
        route_intake<span>router: resume, all six answers, or next question?</span>
      </p>
      <p className={`g-arr${on("route", "resume")}`} style={{ gridColumn: 1, gridRow: 4 }}>↓</p>
      <p className={`g-arr${on("route", "conversation")}`} style={{ gridColumn: 2, gridRow: 4 }}>↓</p>
      <p className={`g-arr${on("route", "ask")}`} style={{ gridColumn: 3, gridRow: 4 }}>↓</p>
      <p className={`g-node${on("resume")}`} style={{ gridColumn: 1, gridRow: 5 }}>extract_from_<wbr />resume</p>
      <p className={`g-node${on("conversation")}`} style={{ gridColumn: 2, gridRow: 5 }}>extract_from_<wbr />conversation</p>
      <p className={`g-node${on("ask")}`} style={{ gridColumn: 3, gridRow: 5 }}>ask_next_<wbr />question</p>
      <p className={`g-arr${on("resume", "validate")}`} style={{ gridColumn: 1, gridRow: 6 }}>↓</p>
      <p className={`g-arr${on("conversation", "validate")}`} style={{ gridColumn: 2, gridRow: 6 }}>↓</p>
      <div className={`g-skip${on("ask", "end")}`} style={{ gridColumn: 3, gridRow: "6 / 9" }}><div /><p>↓</p></div>
      <p className={`g-node${on("validate")}`} style={{ gridColumn: "1 / 3", gridRow: 7 }}>
        validate_profile<span>code, not the model, checks the result</span>
      </p>
      <p className={`g-arr${on("validate", "end")}`} style={{ gridColumn: "1 / 3", gridRow: 8 }}>↓</p>
      <p className={`g-node term${on("end")}`} style={{ gridColumn: "1 / 4", gridRow: 9 }}>END</p>
    </div>
  );
}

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

      <CoachGraph active={result ? (result.question ? "ask" : result.path) : null} />
      <p className="graph-caption">
        {result
          ? "Gold shows the path your last run took through the graph."
          : "Run it below, and the path your request takes through the graph lights up in gold."}
      </p>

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
