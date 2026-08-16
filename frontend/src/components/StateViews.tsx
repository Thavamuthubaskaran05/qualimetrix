export function LoadingState({ label = "Loading..." }: { label?: string }) {
  return <div className="state-view state-loading">{label}</div>;
}

export function ErrorState({ message }: { message: string }) {
  return (
    <div className="state-view state-error">
      <strong>Something went wrong.</strong>
      <span>{message}</span>
    </div>
  );
}

export function EmptyState({ message = "No data — connect a source." }: { message?: string }) {
  return <div className="state-view state-empty">{message}</div>;
}
