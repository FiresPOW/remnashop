interface BannerMediaProps {
  url: string;
  isVideo: boolean;
  className: string;
}

/** An mp4 banner plays muted on a loop, the way Telegram shows an animation. */
export function BannerMedia({ url, isVideo, className }: BannerMediaProps) {
  return isVideo ? (
    <video src={url} autoPlay loop muted playsInline className={className} />
  ) : (
    <img src={url} alt="" className={className} />
  );
}
