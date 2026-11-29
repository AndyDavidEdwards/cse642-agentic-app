import { content } from "./content.js";

export default function Landing() {
  return (
    <div className="page">
      <nav>
        <img className="logo" src={content.logo.src} alt={content.logo.alt} />
        <a className="nav-cta" href="/ask">Ask the assistant</a>
      </nav>
      <header className="hero">
        <div className="hero-row">
          <div>
          <p className="eyebrow">{content.name}</p>
          <h1>
            {content.headline.split("→").map((part, i) => (
              <span key={i}>
                {i > 0 && <span className="arrow">→ </span>}
                {part.trim()}{" "}
              </span>
            ))}
          </h1>
          </div>
          <img className="headshot" src={content.photo.src} alt={content.photo.alt} />
        </div>
      </header>
      <p className="intro">{content.intro}</p>
      <h2>What I do</h2>
      {content.skills.map((s) => (
        <div className="skill" key={s.title}>
          <strong>{s.title}</strong>
          <span>{s.note}</span>
        </div>
      ))}
      <a className="cta" href={content.contact.href}>{content.contact.label}</a>
      <footer>
        <span>© {new Date().getFullYear()} {content.footer.copyright}</span>
        <span className="footer-links">
          {content.footer.links.map((l) => (
            <a key={l.href} href={l.href} target="_blank" rel="noopener noreferrer">{l.label}</a>
          ))}
        </span>
      </footer>
    </div>
  );
}
