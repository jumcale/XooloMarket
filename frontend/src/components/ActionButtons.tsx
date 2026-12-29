import { Button } from "@/components/ui/button";
import { sortActions } from "@/lib/actions";

interface ActionButtonsProps<A extends string> {
  table: Parameters<typeof sortActions<A>>[0];
  allowed: readonly A[];
  label: (action: A) => string;
  busy: boolean;
  onAction: (action: A) => void;
}

/** A button for each action the API allows, and no others. */
export function ActionButtons<A extends string>(props: ActionButtonsProps<A>) {
  const { table, allowed, label, busy, onAction } = props;
  const actions = sortActions(table, allowed);
  if (actions.length === 0) return null;
  return (
    <div className="flex flex-wrap gap-2" aria-busy={busy}>
      {actions.map((action) => (
        <Button
          key={action}
          variant={table[action].variant}
          disabled={busy}
          onClick={() => {
            onAction(action);
          }}
        >
          {label(action)}
        </Button>
      ))}
    </div>
  );
}
