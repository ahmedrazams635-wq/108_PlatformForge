import { ReactNode, useState } from 'react';
import {
  EmptyState,
  Progress,
  StatusError,
  StatusOK,
  StatusPending,
  StatusRunning,
  StatusWarning,
  WarningPanel,
} from '@backstage/core-components';
import Snackbar from '@material-ui/core/Snackbar';
import Alert from '@material-ui/lab/Alert';

export function Loadable<T>(props: {
  resource: { data?: T; error?: Error; loading: boolean };
  empty?: (data: T) => boolean;
  emptyTitle?: string;
  children: (data: T) => ReactNode;
}) {
  const { data, error, loading } = props.resource;
  if (loading) return <Progress />;
  if (!data) {
    return <WarningPanel title="Could not load" message={error?.message} />;
  }
  if (props.empty?.(data)) {
    return (
      <EmptyState
        missing="content"
        title={props.emptyTitle ?? 'Nothing here yet'}
      />
    );
  }
  return <>{props.children(data)}</>;
}

export const Status = ({ value }: { value: string }) => {
  let Icon = StatusPending;
  if (
    ['ready', 'succeeded', 'Synced', 'Healthy', 'Running', 'ok'].includes(value)
  )
    Icon = StatusOK;
  else if (
    ['failed', 'rejected', 'Degraded', 'Failed', 'unreachable'].includes(value)
  )
    Icon = StatusError;
  else if (
    [
      'provisioning',
      'planning',
      'applying',
      'configuring',
      'Progressing',
    ].includes(value)
  )
    Icon = StatusRunning;
  else if (
    ['pending_approval', 'awaiting_plan_review', 'OutOfSync'].includes(value)
  )
    Icon = StatusWarning;
  return <Icon>{value.replace(/_/g, ' ')}</Icon>;
};

/** Runs an action and reports success or the API's error message. */
export function useAction(after?: () => void) {
  const [result, setResult] = useState<{ ok: boolean; text: string }>();
  const [busy, setBusy] = useState(false);
  const run = async (action: () => Promise<unknown>, success: string) => {
    setBusy(true);
    try {
      await action();
      setResult({ ok: true, text: success });
      after?.();
    } catch (error) {
      setResult({ ok: false, text: (error as Error).message });
    } finally {
      setBusy(false);
    }
  };
  const toast = (
    <Snackbar
      open={!!result}
      autoHideDuration={6000}
      onClose={() => setResult(undefined)}
    >
      {result && (
        <Alert
          severity={result.ok ? 'success' : 'error'}
          onClose={() => setResult(undefined)}
        >
          {result.text}
        </Alert>
      )}
    </Snackbar>
  );
  return { run, busy, toast };
}
