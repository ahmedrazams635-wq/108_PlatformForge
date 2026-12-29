import { FormEvent, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Content, InfoCard, Link, Table } from '@backstage/core-components';
import Button from '@material-ui/core/Button';
import Grid from '@material-ui/core/Grid';
import MenuItem from '@material-ui/core/MenuItem';
import TextField from '@material-ui/core/TextField';
import {
  Application,
  Me,
  Page,
  Template,
  usePlatformApi,
  useResource,
} from './api';
import { Loadable, Status, useAction } from './common';

export const CreateForm = ({ onCreated }: { onCreated: () => void }) => {
  const api = usePlatformApi();
  const templates = useResource<Template[]>('/templates');
  const me = useResource<Me>('/me');
  const teams = useResource<Page<{ slug: string }>>('/teams?limit=100');
  const [params] = useSearchParams();
  const [form, setForm] = useState({
    name: '',
    team: '',
    template_id: params.get('template') ?? '',
    description: '',
  });
  const [parameters, setParameters] = useState<Record<string, string>>({});
  const selected = templates.data?.find(t => t.id === form.template_id);
  const { run, busy, toast } = useAction(onCreated);
  const set =
    (key: keyof typeof form) => (e: { target: { value: string } }) => {
      setForm({ ...form, [key]: e.target.value });
      if (key === 'template_id') setParameters({});
    };
  const mine = me.data?.roles.includes('platform-admin')
    ? teams.data?.items.map(t => t.slug)
    : me.data?.teams;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    run(
      () => api('/applications', { ...form, parameters }),
      `Application ${form.name} created`,
    );
  };

  return (
    <InfoCard title="Create an application">
      <form onSubmit={submit}>
        <TextField
          fullWidth
          required
          id="pf-applicationspage-name"
          label="Name"
          value={form.name}
          onChange={set('name')}
          helperText="3-30 lowercase letters, digits and hyphens"
        />
        <TextField
          fullWidth
          required
          select
          id="pf-applicationspage-template"
          label="Template"
          value={selected ? form.template_id : ''}
          onChange={set('template_id')}
          helperText={selected?.description}
        >
          {(templates.data ?? []).map(t => (
            <MenuItem key={t.id} value={t.id}>
              {t.title}
            </MenuItem>
          ))}
        </TextField>
        {Object.entries(selected?.parameters ?? {}).map(([name, spec]) => (
          <TextField
            key={name}
            fullWidth
            select={!!spec.enum}
            id={`pf-param-${name}`}
            label={name.replace(/_/g, ' ')}
            value={parameters[name] ?? spec.default ?? ''}
            onChange={e =>
              setParameters({ ...parameters, [name]: e.target.value })
            }
          >
            {spec.enum?.map(option => (
              <MenuItem key={option} value={option}>
                {option}
              </MenuItem>
            ))}
          </TextField>
        ))}
        <TextField
          fullWidth
          required
          select
          id="pf-applicationspage-owning-team"
          label="Owning team"
          value={form.team}
          onChange={set('team')}
        >
          {(mine ?? []).map(t => (
            <MenuItem key={t} value={t}>
              {t}
            </MenuItem>
          ))}
        </TextField>
        <TextField
          fullWidth
          id="pf-applicationspage-description"
          label="Description"
          value={form.description}
          onChange={set('description')}
        />
        <Button
          type="submit"
          color="primary"
          variant="contained"
          disabled={busy}
        >
          {busy ? 'Creating…' : 'Create'}
        </Button>
      </form>
      {toast}
    </InfoCard>
  );
};

export const ApplicationsPage = () => {
  const apps = useResource<Page<Application>>('/applications?limit=100');
  return (
    <Content>
      <Grid container spacing={3}>
        <Grid item xs={12} md={4}>
          <CreateForm onCreated={apps.reload} />
        </Grid>
        <Grid item xs={12} md={8}>
          <Loadable
            resource={apps}
            empty={d => !d.total}
            emptyTitle="No applications for your teams"
          >
            {data => (
              <Table<Application>
                title={`Applications (${data.total})`}
                options={{ paging: false, search: true }}
                data={data.items}
                columns={[
                  {
                    title: 'Name',
                    field: 'name',
                    render: a => (
                      <Link to={`/platform/applications/${a.id}`}>
                        {a.name}
                      </Link>
                    ),
                  },
                  { title: 'Team', field: 'team' },
                  { title: 'Template', field: 'template_id' },
                  {
                    title: 'Environments',
                    render: a =>
                      a.environments.length
                        ? a.environments.map(e => (
                            <div key={e.id}>
                              {e.tier}: <Status value={e.status} />
                            </div>
                          ))
                        : 'none',
                  },
                ]}
              />
            )}
          </Loadable>
        </Grid>
      </Grid>
    </Content>
  );
};
