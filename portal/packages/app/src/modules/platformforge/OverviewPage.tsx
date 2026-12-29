import {
  Content,
  InfoCard,
  Link,
  StructuredMetadataTable,
} from '@backstage/core-components';
import Grid from '@material-ui/core/Grid';
import Typography from '@material-ui/core/Typography';
import { useResource } from './api';
import { Loadable } from './common';

type Overview = {
  requests_by_status: Record<string, number>;
  environments_by_status: Record<string, number>;
  active_environments: number;
  allocated_quota: { cpu: number; memory_gi: number; note: string };
  measured_usage: {
    available: boolean;
    reason?: string;
    environments?: number;
    cpu_millicores?: number;
    memory_mib?: number;
  };
  recent_failures: { id: string; namespace: string; error: string | null }[];
  recent_deployments: {
    namespace: string;
    kind: string;
    image_tag: string;
    created_at: string;
  }[];
  components: Record<string, string>;
};

const Card = ({
  title,
  data,
}: {
  title: string;
  data: Record<string, unknown>;
}) => (
  <Grid item xs={12} md={4}>
    <InfoCard title={title}>
      {Object.keys(data).length ? (
        <StructuredMetadataTable metadata={data} />
      ) : (
        <Typography>No activity yet</Typography>
      )}
    </InfoCard>
  </Grid>
);

export const OverviewPage = () => {
  const overview = useResource<Overview>('/platform/overview', 10000);
  return (
    <Content>
      <Loadable resource={overview}>
        {data => (
          <Grid container spacing={3}>
            <Card title="Environments" data={data.environments_by_status} />
            <Card
              title="Provisioning requests"
              data={data.requests_by_status}
            />
            <Card title="Platform components" data={data.components} />
            <Card
              title="Allocated quota"
              data={{
                cpu: data.allocated_quota.cpu,
                memoryGi: data.allocated_quota.memory_gi,
              }}
            />
            <Card
              title="Measured usage (metrics-server)"
              data={
                data.measured_usage.available
                  ? {
                      cpuMillicores: data.measured_usage.cpu_millicores,
                      memoryMiB: data.measured_usage.memory_mib,
                      environments: data.measured_usage.environments,
                    }
                  : { status: data.measured_usage.reason }
              }
            />
            <Grid item xs={12} md={4}>
              <InfoCard title="Recent deployments">
                {data.recent_deployments.length === 0 && (
                  <Typography variant="body2">No deployments yet</Typography>
                )}
                {data.recent_deployments.map(d => (
                  <Typography
                    key={`${d.namespace}-${d.created_at}`}
                    variant="body2"
                  >
                    {d.namespace}: {d.kind} <b>{d.image_tag}</b> ·{' '}
                    {new Date(d.created_at).toLocaleString()}
                  </Typography>
                ))}
              </InfoCard>
            </Grid>
            <Grid item xs={12}>
              <InfoCard title="Failed operations">
                {data.recent_failures.length === 0 && (
                  <Typography variant="body2">
                    No failed provisioning requests
                  </Typography>
                )}
                {data.recent_failures.map(f => (
                  <Typography key={f.id} variant="body2">
                    <Link to="/platform/requests">{f.namespace}</Link>:{' '}
                    {f.error?.split('\n')[0]}
                  </Typography>
                ))}
              </InfoCard>
            </Grid>
            <Grid item xs={12}>
              <Typography variant="body2">
                Allocated quota is what ready environments reserve; measured
                usage is what their pods consume now.
              </Typography>
            </Grid>
          </Grid>
        )}
      </Loadable>
    </Content>
  );
};
