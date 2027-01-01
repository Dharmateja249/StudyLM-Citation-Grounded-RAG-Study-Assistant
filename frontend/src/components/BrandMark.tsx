export function BrandMark({ size = 30 }: { size?: number }) {
  return (
    <img
      src="/studylm.svg"
      alt=""
      width={size}
      height={size}
      className="shrink-0"
    />
  );
}
