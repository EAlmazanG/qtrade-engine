type View = {
  label: string;
  current: boolean;
  open?: () => void;
};

export function WorkspaceViews({
  name,
  views,
  disabled = false,
}: {
  name: string;
  views: View[];
  disabled?: boolean;
}) {
  return (
    <nav className="workspace-views" aria-label={name}>
      {views.map(({ label, current, open }) =>
        open ? (
          <button
            key={label}
            type="button"
            disabled={disabled}
            aria-current={current ? 'page' : undefined}
            onClick={open}
          >
            {label}
          </button>
        ) : (
          <span key={label} aria-current={current ? 'page' : undefined}>
            {label}
          </span>
        ),
      )}
    </nav>
  );
}
