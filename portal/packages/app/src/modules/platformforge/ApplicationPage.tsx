import { useState } from 'react';
import { useParams } from 'react-router-dom';
import {
  Content,
  ContentHeader,
  InfoCard,
  Link,
} from '@backstage/core-components';
import Box from '@material-ui/core/Box';
import Button from '@material-ui/core/Button';
import Grid from '@material-ui/core/Grid';
import MenuItem from '@material-ui/core/MenuItem';
import TextField from '@material-ui/core/TextField';
import Typography from '@material-ui/core/Typography';
import {
  Application,
  Deployment,
  Environment,
  Page,
  ProvisioningRequest,
  SyncStatus,
  usePlatformApi,
  useResource,
} from './api';
import { ResourcesPanel } from './ResourcesPanel';
import { Loadable, Status, useAction } from './common';

const TIERS = ['development', 'staging', 'production'] as const;

const RequestForm = ({
  app,
  onDone,
}: {
  app: Application;
  onDone: () => void;
}) => {
  const api = usePlatformApi();
  const [tier, setTier] = useState<string>('development');
  const [size, setSize] = useState('small');
  const [justification, setJustification] = useState('');
  const { run, busy, toast } = useAction(onDone);
  return (
    <InfoCard title="Request an environment">
      <TextField
        select
        fullWidth
        id="pf-applicationpage-tier"
        label="Tier"
        value={tier}
        onChange={e => setTier(e.target.value)}
      >
        {TIERS.map(t => (
          <MenuItem key={t} value={t}>
            {t}
          </MenuItem>
        ))}
      </TextField>
      <TextField
        select
        fullWidth
        id="pf-applicationpage-size"
        label="Size"
        value={size}
        onChange={e => setSize(e.target.value)}
      >
        {['small', 'medium', 'large'].map(s => (
          <MenuItem key={s} value={s}>
            {s}
          </MenuItem>
        ))}
      </TextField>
      {tier === 'production' && (
        <TextField
          fullWidth
          multiline
          id="pf-applicationpage-justification"
          label="Justification"
          value={justification}
          onChange={e => setJustification(e.target.value)}
        />
      )}
      <Button
        color="primary"
        variant="contained"
        disabled={busy}
        onClick={() =>
          run(
            () =>
              api(`/applications/${app.id}/environments`, {
                tier,
                size,
                justification,
              }),
            'Request submitted. Follow it under Requests.',
          )
        }
      >
        Request
      </Button>
      {toast}
    </InfoCard>
  );
};

export const GitOpsStatus = ({ status }: { status?: SyncStatus }) => {
  if (!status) return <Typography variant="body2">Argo CD: …</Typography>;
  if (!status.available) {
    return <Typography variant="body2">Argo CD: {status.reason}</Typography>;
  }
  return (
    <Box my={1}>
      <Typography variant="subtitle2">Argo CD</Typography>
      <Status value={status.sync || 'Unknown'} />{' '}
      <Status value={status.health || 'Unknown'} />
      {status.revision && (
        <Typography variant="body2">
          Synced revision <code>{status.revision.slice(0, 7)}</code>
          {status.history?.length
            ? ` · ${status.history.length} sync(s) recorded`
            : ''}
        </Typography>
      )}
      {!!status.drifted?.length && (
        <Typography variant="body2" color="error">
          Drift from Git: {status.drifted.join(', ')}
        </Typography>
      )}
      {status.message && status.sync !== 'Synced' && (
        <Typography variant="body2">{status.message}</Typography>
      )}
    </Box>
  );
};

const ProvisioningHistory = ({ applicationId }: { applicationId: string }) => {
  const requests = useResource<Page<ProvisioningRequest>>(
    `/provisioning-requests?limit=20&application_id=${applicationId}`,
    5000,
  );
  return (
    <InfoCard title="Provisioning history">
      <Loadable
        resource={requests}
        empty={d => !d.total}
        emptyTitle="No environments requested yet"
      >
        {data => (
          <>
            {data.items.map(r => (
              <Typography key={r.id} variant="body2" component="div">
                {new Date(r.created_at).toLocaleString()} · {r.tier} ·{' '}
                <Status value={r.status} />
              </Typography>
            ))}
            <Link to="/platform/requests">Open requests for logs</Link>
          </>
        )}
      </Loadable>
    </InfoCard>
  );
};

const EnvironmentCard = ({ env }: { env: Environment }) => {
  const api = usePlatformApi();
  const history = useResource<Page<Deployment>>(
    `/environments/${env.id}/deployments?limit=10`,
  );
  const sync = useResource<SyncStatus>(
    `/environments/${env.id}/sync-status`,
    10000,
  );
  const [tag, setTag] = useState('');
  const { run, busy, toast } = useAction(history.reload);
  const ready = env.status === 'ready';
  return (
    <InfoCard title={env.tier} subheader={`${env.namespace} · ${env.size}`}>
      <Status value={env.status} />
      {env.execution_mode === 'dry-run' && (
        <Typography variant="caption" display="block">
          Dry run: no infrastructure was created.
        </Typography>
      )}
      <GitOpsStatus status={sync.data} />
      {env.tier === 'development' ? (
        <>
          <TextField
            id={`pf-tag-${env.id}`}
            label="Image tag"
            value={tag}
            onChange={e => setTag(e.target.value)}
          />
          <Button
            disabled={!ready || !tag || busy}
            onClick={() =>
              run(
                () =>
                  api(`/environments/${env.id}/deployments`, {
                    image_tag: tag,
                  }),
                'Desired state committed',
              )
            }
          >
            Deploy
          </Button>
        </>
      ) : (
        <Button
          disabled={!ready || busy}
          onClick={() =>
            run(
              () => api(`/environments/${env.id}/promote`, {}),
              'Promotion committed',
            )
          }
        >
          Promote from previous tier
        </Button>
      )}
      {ready && <ResourcesPanel environmentId={env.id} />}
      <Typography variant="subtitle2">Deployment history</Typography>
      <Loadable resource={history}>
        {data =>
          data.total === 0 ? (
            <Typography variant="body2">No deployments yet</Typography>
          ) : (
            <>
              {data.items.map((d, i) => (
                <Typography key={d.id} variant="body2">
                  {d.kind} <b>{d.image_tag}</b>{' '}
                  <code>{d.git_revision.slice(0, 7)}</code>
                  {i > 0 && (
                    <Button
                      size="small"
                      disabled={busy}
                      onClick={() =>
                        run(
                          () =>
                            api(`/environments/${env.id}/rollback`, {
                              deployment_id: d.id,
                            }),
                          `Rolled back to ${d.image_tag}`,
                        )
                      }
                    >
                      Roll back
                    </Button>
                  )}
                </Typography>
              ))}
            </>
          )
        }
      </Loadable>
      {toast}
    </InfoCard>
  );
};

export const ApplicationPage = () => {
  const { id } = useParams();
  const app = useResource<Application>(`/applications/${id}`, 10000);
  return (
    <Content>
      <Loadable resource={app}>
        {data => (
          <>
            <ContentHeader
              title={data.name}
              description={`Owned by ${data.team} · ${data.template_id} ${data.template_version}`}
            >
              <Link to={`/catalog/default/component/${data.name}`}>
                Catalog entry and docs
              </Link>
            </ContentHeader>
            <Grid container spacing={3}>
              {data.environments.map(env => (
                <Grid item xs={12} md={4} key={env.id}>
                  <EnvironmentCard env={env} />
                </Grid>
              ))}
              <Grid item xs={12} md={4}>
                <RequestForm app={data} onDone={app.reload} />
              </Grid>
              <Grid item xs={12} md={8}>
                <ProvisioningHistory applicationId={data.id} />
              </Grid>
            </Grid>
          </>
        )}
      </Loadable>
    </Content>
  );
};
