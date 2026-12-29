import Box from '@material-ui/core/Box';
import Typography from '@material-ui/core/Typography';
import { Resources, useResource } from './api';
import { Loadable } from './common';

/** What the cluster reports right now; nothing here is estimated. */
export const ResourcesView = ({ data }: { data: Resources }) => {
  if (!data.available) {
    return <Typography variant="body2">{data.reason}</Typography>;
  }
  return (
    <>
      {data.deployments?.length ? (
        data.deployments.map(d => (
          <Typography key={d.name} variant="body2">
            {d.name}: {d.ready}/{d.desired} ready · <code>{d.image}</code>
          </Typography>
        ))
      ) : (
        <Typography variant="body2">No workloads running yet</Typography>
      )}
      {data.pods?.map(p => (
        <Typography key={p.name} variant="caption" display="block">
          {p.name} · {p.phase} · {p.restarts} restart(s)
        </Typography>
      ))}
      {data.quota?.map((q, i) => (
        <Typography key={i} variant="body2">
          Quota used:{' '}
          {Object.keys(q.hard)
            .sort()
            .map(k => `${k} ${q.used[k] ?? '0'}/${q.hard[k]}`)
            .join(', ')}
        </Typography>
      ))}
      {data.autoscalers?.map(a => (
        <Typography key={a.name} variant="body2">
          Autoscaler: {a.current} replica(s), range {a.min}-{a.max}
        </Typography>
      ))}
      <Typography variant="body2">
        Usage:{' '}
        {data.usage?.available
          ? `${data.usage.cpu_millicores}m CPU, ${data.usage.memory_mib} MiB`
          : data.usage?.reason ?? 'not available'}
      </Typography>
    </>
  );
};

export const ResourcesPanel = ({
  environmentId,
}: {
  environmentId: string;
}) => {
  const resources = useResource<Resources>(
    `/environments/${environmentId}/resources`,
    10000,
  );
  return (
    <Box my={1}>
      <Typography variant="subtitle2">Cluster resources</Typography>
      <Loadable resource={resources}>
        {data => <ResourcesView data={data} />}
      </Loadable>
    </Box>
  );
};
