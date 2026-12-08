// Dimmed CCTV clip playing behind every section (YouTube, muted, looped).
// Fixed while the page scrolls and not interactive: background only.
const VIDEO_ID = "CVuWaq0FoO4";

const params = new URLSearchParams({
  autoplay: "1",
  mute: "1",
  loop: "1",
  playlist: VIDEO_ID, // required for loop to work
  controls: "0",
  playsinline: "1",
  rel: "0",
  disablekb: "1",
  iv_load_policy: "3",
  modestbranding: "1",
});

export default function BackgroundVideo() {
  return (
    <div className="bg-video" aria-hidden="true">
      <iframe
        src={`https://www.youtube-nocookie.com/embed/${VIDEO_ID}?${params}`}
        title="Дэлгүүрийн камерын бичлэг"
        allow="autoplay; encrypted-media; picture-in-picture"
        tabIndex={-1}
        loading="eager"
      />
    </div>
  );
}
