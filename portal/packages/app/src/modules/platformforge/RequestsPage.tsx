import { useState } from 'react';
import { Content, Table } from '@backstage/core-components';
import Button from '@material-ui/core/Button';
import Dialog from '@material-ui/core/Dialog';
import DialogContent from '@material-ui/core/DialogContent';
import DialogTitle from '@material-ui/core/DialogTitle';
import Typography from '@material-ui/core/Typography';
import { Page, ProvisioningRequest, usePlatformApi, useResource } from './api';
import { Loadable, Status, useAction } from './common';

const Detail = ({ id, onClose }: { id: string; onClose: () => void }) => {
  const api = usePlatformApi();
  const request = useResource<ProvisioningRequest>(
    `/provisioning-requests/${id}`,
    3000,
  );
  const { run, busy, toast } = useAction(request.reload);
  const act = (action: string, body: object, done: string) => () =>
    run(() => api(`/provisioning-requests/${id}/${action}`, body), done);
  return (
    <Dialog open maxWidth="md" fullWidth onClose={onClose}>
      <DialogTitle>Provisioning request</DialogTitle>
      <DialogContent>
        <Loadable resource={request}>
          {data => (
            <>
              <Typography>
                {data.namespace} ({data.tier})
              </Typography>
              <Status value={data.status} />
              {data.error && (
                <Typography color="error">{data.error}</Typography>
              )}
              {['pending_approval', 'awaiting_plan_review'].includes(
                data.status,
              ) && (
                <>
                  <Button
                    color="primary"
                    disabled={busy}
                    onClick={act(
                      'decision',
                      { approve: true, plan_hash: data.plan_hash },
                      'Approved',
                    )}
                  >
                    Approve
                  </Button>
                  <Button
                    disabled={busy}
                    onClick={act('decision', { approve: false }, 'Rejected')}
                  >
                    Reject
                  </Button>
                  <Button
                    disabled={busy}
                    onClick={act('cancel', {}, 'Cancelled')}
                  >
                    Cancel
                  </Button>
                </>
              )}
              {data.status === 'failed' && (
                <Button
                  color="primary"
                  disabled={busy}
                  onClick={act('retry', {}, 'Queued again')}
                >
                  Retry
                </Button>
              )}
              {data.plan && (
                <>
                  <Typography variant="subtitle2">
                    Plan ({data.plan.mode})
                  </Typography>
                  {data.plan.changes.map(c => (
                    <Typography key={c.address} variant="body2">
                      {c.actions.join(', ')} <code>{c.address}</code>
                    </Typography>
                  ))}
                </>
              )}
              <Typography variant="subtitle2">Log</Typography>
              {data.logs?.map((l, i) => (
                <Typography
                  key={i}
                  variant="body2"
                  style={{ whiteSpace: 'pre-wrap' }}
                >
                  {new Date(l.ts).toLocaleTimeString()} {l.message}
                </Typography>
              ))}
            </>
          )}
        </Loadable>
        {toast}
      </DialogContent>
    </Dialog>
  );
};

export const RequestsPage = () => {
  const requests = useResource<Page<ProvisioningRequest>>(
    '/provisioning-requests?limit=100',
    5000,
  );
  const [open, setOpen] = useState<string>();
  return (
    <Content>
      <Loadable
        resource={requests}
        empty={d => !d.total}
        emptyTitle="No provisioning requests"
      >
        {data => (
          <Table<ProvisioningRequest>
            title="Provisioning requests"
            options={{ paging: true, pageSize: 20 }}
            data={data.items}
            onRowClick={(_, row) => setOpen(row?.id)}
            columns={[
              { title: 'Application', field: 'application' },
              { title: 'Tier', field: 'tier' },
              { title: 'Status', render: r => <Status value={r.status} /> },
              { title: 'Attempts', field: 'attempts' },
              {
                title: 'Requested',
                render: r => new Date(r.created_at).toLocaleString(),
              },
            ]}
          />
        )}
      </Loadable>
      {open && <Detail id={open} onClose={() => setOpen(undefined)} />}
    </Content>
  );
};
