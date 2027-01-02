type IconKind = "verified" | "warning" | "conflict" | "dot";

export default function StatusIcon({
  kind,
  className = "h-3.5 w-3.5 shrink-0",
}: {
  kind: IconKind;
  className?: string;
}) {
  if (kind === "dot") {
    return (
      <svg aria-hidden="true" viewBox="0 0 8 8" fill="currentColor" className={`h-2 w-2 shrink-0 ${className}`}>
        <circle cx="4" cy="4" r="3" />
      </svg>
    );
  }
  if (kind === "verified") {
    return (
      <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" className={className}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M3.5 8.5 6.5 11.5 12.5 4.5" />
      </svg>
    );
  }
  if (kind === "conflict") {
    return (
      <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" className={className}>
        <path strokeLinecap="round" d="M4.5 4.5l7 7m0-7l-7 7" />
      </svg>
    );
  }
  return (
    <svg aria-hidden="true" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.75" className={className}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M8 5.2v3.6m0 2.4h.01M7.1 2.6 1.9 11.8A1 1 0 0 0 2.8 13.3h10.4a1 1 0 0 0 .9-1.5L8.9 2.6a1 1 0 0 0-1.8 0Z" />
    </svg>
  );
}
