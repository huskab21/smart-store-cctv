// Animated camera lens: rotating rings, radar-like sweep, REC badge, detection boxes.
// CSS-only animation, so it stays a server component.
export default function CameraLens({ small = false }: { small?: boolean }) {
  return (
    <div className={`lens-stage${small ? " sm" : ""}`} aria-hidden="true">
      <svg className="lens-rings" viewBox="0 0 1000 1000">
        <circle cx="500" cy="500" r="330" />
        <circle cx="500" cy="500" r="395" />
        <circle cx="500" cy="500" r="470" />
      </svg>
      <div className="sweep"></div>
      <div className="lens">
        <i className="iris"></i>
        <i className="pupil"></i>
        <i className="glint"></i>
      </div>
      {!small && (
        <>
          <div className="hud hud-tl">
            <b className="rec"></b>REC · CAM 01
          </div>
          <div className="hud hud-br">LIVE · AI</div>
          <div className="det det-a">
            <span>хүн · 92%</span>
          </div>
          <div className="det det-b">
            <span>тавиур #4 · 18%</span>
          </div>
        </>
      )}
    </div>
  );
}
