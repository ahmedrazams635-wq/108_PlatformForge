import { Content, Table } from '@backstage/core-components';
import { Page, useResource } from './api';
import { Loadable } from './common';

type AuditEvent = {
  ts: string;
  actor: string;
  actor_name: string | null;
  action: string;
  target: string;
  details: Record<string, unknown>;
};

export const AuditPage = () => {
  const events = useResource<Page<AuditEvent>>(
    '/audit-events?limit=100',
    10000,
  );
  return (
    <Content>
      <Loadable
        resource={events}
        empty={d => !d.total}
        emptyTitle="No audit events"
      >
        {data => (
          <Table<AuditEvent>
            title={`Audit log (latest ${data.items.length} of ${data.total})`}
            options={{ paging: true, pageSize: 20 }}
            data={data.items}
            columns={[
              {
                title: 'When',
                render: e => new Date(e.ts).toLocaleString(),
              },
              { title: 'Who', render: e => e.actor_name ?? e.actor },
              { title: 'Action', field: 'action' },
              { title: 'Target', field: 'target' },
              {
                title: 'Details',
                render: e =>
                  Object.entries(e.details)
                    .map(([k, v]) => `${k}=${String(v).slice(0, 40)}`)
                    .join(' '),
              },
            ]}
          />
        )}
      </Loadable>
    </Content>
  );
};
