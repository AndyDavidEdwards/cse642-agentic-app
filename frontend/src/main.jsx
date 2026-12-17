import { createRoot } from "react-dom/client";
import Landing from "./Landing.jsx";
import Ask from "./Ask.jsx";
import Coach from "./Coach.jsx";
import "./styles.css";

// No router library: "/" is the landing page, "/ask" is the chat from Session 3,
// "/coach" is the Career Companion from Session 9 (LangGraph).
const path = window.location.pathname;
const Page = path.startsWith("/coach") ? Coach : path.startsWith("/ask") ? Ask : Landing;
createRoot(document.getElementById("root")).render(<Page />);
