import { content } from "./content.js";

export default function Landing() {
  return (
    <div className="page">
      <nav>
        <img className="logo" src={content.logo.src} alt={content.logo.alt} />
        <a href="/ask">Ask the assistant</a>
      </nav>
      <header className="hero">
        <div>
          <p className="eyebrow">{content.headline}</p>
          <h1>{content.name}</h1>
          <p className="intro">{content.intro}</p>
        </div>
        <img className="headshot" src={content.photo.src} alt={content.photo.alt} />
      </header>
      <h2>What I do</h2>
      {content.skills.map((s) => (
        <div className="skill" key={s.title}>
          <strong>{s.title}</strong>
          <span>{s.note}</span>
        </div>
      ))}
      <a className="cta" href={content.contact.href}>{content.contact.label}</a>
    </div>
  );
}
