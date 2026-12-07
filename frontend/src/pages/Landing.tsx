import { Link } from "react-router-dom";
import { Brand } from "../components/Brand";
import { SpiritLevel } from "../components/SpiritLevel";
import { PORTALS, ROLES } from "../portals";

export default function Landing() {
  return (
    <div className="landing">
      <div className="landing-copy">
        <Brand />
        <h1>Know where every project stands.</h1>
        <p className="lede">
          SiteScribe reads meeting notes and site documents, finds the tasks, risks and delays hiding in them,
          and shows what needs attention first.
        </p>
        <ul className="doors" aria-label="Sign in">
          {ROLES.map((role) => (
            <li key={role}>
              <Link to={`/${role}/login`}>
                <strong>{PORTALS[role].name}</strong>
                <span>{PORTALS[role].blurb}</span>
              </Link>
            </li>
          ))}
        </ul>
      </div>
      <div className="landing-art">
        <SpiritLevel score={100} status="green" size="lg" />
        <p>Level means on schedule. As delays and risks build up, the bubble drifts.</p>
      </div>
    </div>
  );
}
