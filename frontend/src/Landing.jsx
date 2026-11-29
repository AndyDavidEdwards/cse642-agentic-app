import { content } from "./content.js";

// The first Contact link is the booking link; every "book" button uses it.
const booking = content.contact.links[0];
const external = (href) => (href.startsWith("http") ? { target: "_blank", rel: "noopener noreferrer" } : {});
const pad = (i) => String(i + 1).padStart(2, "0");

function SectionHead({ label, title, blurb }) {
  return (
    <>
      <h2>{label}</h2>
      {title && <p className="section-title">{title}</p>}
      {blurb && <p className="section-blurb">{blurb}</p>}
    </>
  );
}

export default function Landing() {
  const { services, approach, engage, contact } = content;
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

      {services && (
        <section id="services">
          <SectionHead label="Services" title={services.title} blurb={services.blurb} />
          {services.items.map((s) => (
            <div className="skill" key={s.title}>
              <strong>{s.title}</strong>
              <span>{s.text}</span>
            </div>
          ))}
        </section>
      )}

      {approach && (
        <section id="approach">
          <SectionHead label="Approach" title={approach.title} blurb={approach.blurb} />
          <ol className="steps">
            {approach.steps.map((s, i) => (
              <li key={s.title}>
                <span className="step-num">{pad(i)}</span>
                <div>
                  <strong>{s.title}</strong>
                  <p>{s.text}</p>
                </div>
              </li>
            ))}
          </ol>
          {approach.timeline.length > 0 && (
            <ol className="timeline" aria-label="Engagement timeline">
              {approach.timeline.map((t) => (
                <li key={t.title}>
                  <span className="timeline-when">{t.title}</span>
                  <p>{t.text}</p>
                </li>
              ))}
            </ol>
          )}
        </section>
      )}

      {engage && (
        <section id="engage">
          <SectionHead label="Work with me" title={engage.title} blurb={engage.blurb} />
          <div className="offers">
            {engage.offers.map((o) => (
              <div className={`offer${o.featured ? " featured" : ""}`} key={o.name}>
                <div className="offer-name">{o.name}</div>
                {o.length && <div className="offer-length">{o.length}</div>}
                <div className="offer-price">{o.price}</div>
                <p className="offer-summary">{o.summary}</p>
                <ul>
                  {o.includes.map((x) => <li key={x}>{x}</li>)}
                </ul>
                <a className={o.featured ? "cta" : "btn-outline"} href={booking.href} {...external(booking.href)}>
                  {o.button}
                </a>
              </div>
            ))}
          </div>
        </section>
      )}

      <section id="contact">
        <SectionHead label="Let's talk" title={contact.title} blurb={contact.blurb} />
        <div className="contact-links">
          {contact.links.map((l, i) => (
            <a key={l.href} className={i === 0 ? "cta" : "btn-outline"} href={l.href} {...external(l.href)}>
              {l.label}
            </a>
          ))}
        </div>
      </section>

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
