import { Link } from "react-router-dom";
import {
  LOCKUP_HEIGHT,
  LOCKUP_WIDTH,
  LOGO_COLORS,
  MARK,
  WORD,
  WORD_X,
  WORD_Y,
  type LogoShape,
} from "./logoShapes";

function Shapes({ shapes }: { shapes: LogoShape[] }) {
  return (
    <>
      {shapes.map((shape, index) => (
        <path key={index} d={shape.d} fill={LOGO_COLORS[shape.color]} fillRule="evenodd" />
      ))}
    </>
  );
}

/** The SiteScribe mark on its own (the folded S). */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox={`0 0 ${MARK.width} ${MARK.height}`} aria-hidden="true" focusable="false">
      <Shapes shapes={MARK.shapes} />
    </svg>
  );
}

/** Mark plus wordmark, linking home. */
export function Brand() {
  return (
    <Link to="/" className="brand" aria-label="SiteScribe home">
      <svg
        className="brand-lockup"
        viewBox={`0 0 ${LOCKUP_WIDTH} ${LOCKUP_HEIGHT}`}
        aria-hidden="true"
        focusable="false"
      >
        <Shapes shapes={MARK.shapes} />
        <g transform={`translate(${WORD_X} ${WORD_Y})`}>
          <Shapes shapes={WORD.shapes} />
        </g>
      </svg>
    </Link>
  );
}
