import { useState } from "react";
import { content } from "./content.js";

// The first Contact link is the booking link; every "book" button uses it.
const booking = content.contact.links[0];
const external = (href) => (href.startsWith("http") ? { target: "_blank", rel: "noopener noreferrer" } : {});
const pad = (i) => String(i + 1).padStart(2, "0");

// Pay button when the wiki's payments switch is on and the offer is marked "Checkout: yes";
// otherwise the offer's normal button, which books a call.
function OfferButton({ offer }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const className = offer.featured ? "cta" : "btn-outline";

  if (!(content.payments?.enabled && offer.checkout)) {
    // An offer can have its own booking page (e.g. the strategy session); otherwise the discovery call.
    const href = offer.link || booking.href;
    return (
      <a className={className} href={href} {...external(href)}>
        {offer.button}
      </a>
    );
  }

  async function pay() {
    setBusy(true);
    setError("");
    try {
      const r = await fetch("/api/checkout", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ offer_id: offer.id }),
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.detail || "Checkout is not available right now.");
      window.location.href = data.url;
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }

  return (
    <>
      <button className={`${className} pay`} onClick={pay} disabled={busy}>
        {busy ? "Opening checkout…" : `Pay ${offer.price} with Stripe`}
      </button>
      {error && <p className="pay-error">{error}</p>}
    </>
  );
}

// After paying, send people to the paid offer's own booking page if it has one.
const paidOffer = content.engage?.offers.find((o) => o.checkout && o.link);
const paidBooking = paidOffer ? { href: paidOffer.link, label: `Book your ${paidOffer.name}` } : booking;

// Banner after returning from Stripe Checkout.
function CheckoutNotice() {
  const result = new URLSearchParams(window.location.search).get("checkout");
  if (result === "success") {
    return (
      <div className="notice">
        Payment received. Thank you. Now pick a time for your session:{" "}
        <a href={paidBooking.href} {...external(paidBooking.href)}>{paidBooking.label}</a>
      </div>
    );
  }
  if (result === "cancelled") {
    return <div className="notice">Checkout cancelled. Nothing was charged.</div>;
  }
  return null;
}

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
        <span className="nav-ctas">
          <a className="nav-cta" href="/coach">Career coach demo</a>
          <a className="nav-cta" href="/ask">Ask the assistant</a>
        </span>
      </nav>
      <CheckoutNotice />
      <header className="hero">
        <div className="hero-row">
          <div>
          <p className="eyebrow">{content.name}</p>
          <h1>
            {content.headline.split("→").map((part, i, parts) => {
              if (!part.trim()) return null;
              // An arrow belongs to the word after it ("→ advisor"); a trailing arrow stays on the last word.
              const before = i > 0;
              const after = i === parts.length - 2 && !parts[parts.length - 1].trim();
              return (
                <span key={i}>
                  {/* Each word keeps its arrow on the same line. */}
                  <span className="hw">
                    {before && <span className="arrow">→{" "}</span>}
                    {part.trim()}
                    {after && <span className="arrow">{" "}→</span>}
                  </span>{" "}
                </span>
              );
            })}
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
                <OfferButton offer={o} />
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
          {content.footer.links.map((l) =>
            l.href.startsWith("/") ? (
              <a key={l.href} href={l.href} className="internal">{l.label}</a>
            ) : (
              <a key={l.href} href={l.href} target="_blank" rel="noopener noreferrer">{l.label}</a>
            )
          )}
        </span>
      </footer>
    </div>
  );
}
