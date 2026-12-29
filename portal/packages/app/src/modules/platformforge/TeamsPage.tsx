import { FormEvent, useState } from 'react';
import { Content, InfoCard, Table } from '@backstage/core-components';
import Button from '@material-ui/core/Button';
import Grid from '@material-ui/core/Grid';
import TextField from '@material-ui/core/TextField';
import Typography from '@material-ui/core/Typography';
import { Me, Page, usePlatformApi, useResource } from './api';
import { Loadable, useAction } from './common';

type Team = { id: string; slug: string; name: string };

export const TeamsPage = () => {
  const api = usePlatformApi();
  const me = useResource<Me>('/me');
  const teams = useResource<Page<Team>>('/teams?limit=100');
  const [slug, setSlug] = useState('');
  const [name, setName] = useState('');
  const { run, busy, toast } = useAction(teams.reload);
  const admin = me.data?.roles.includes('platform-admin');

  const submit = (event: FormEvent) => {
    event.preventDefault();
    run(() => api('/teams', { slug, name }), `Team ${slug} created`);
  };

  return (
    <Content>
      <Grid container spacing={3}>
        {admin && (
          <Grid item xs={12} md={4}>
            <InfoCard title="Register a team">
              <form onSubmit={submit}>
                <TextField
                  fullWidth
                  required
                  id="pf-team-slug"
                  label="Slug"
                  value={slug}
                  onChange={e => setSlug(e.target.value)}
                  helperText="Must match the identity provider group name"
                />
                <TextField
                  fullWidth
                  required
                  id="pf-team-name"
                  label="Display name"
                  value={name}
                  onChange={e => setName(e.target.value)}
                />
                <Button
                  type="submit"
                  color="primary"
                  variant="contained"
                  disabled={busy}
                >
                  Register
                </Button>
              </form>
              {toast}
            </InfoCard>
          </Grid>
        )}
        <Grid item xs={12} md={admin ? 8 : 12}>
          <Loadable
            resource={teams}
            empty={d => !d.total}
            emptyTitle="No teams registered"
          >
            {data => (
              <Table<Team>
                title={`Teams (${data.total})`}
                options={{ paging: false, search: false }}
                data={data.items}
                columns={[
                  { title: 'Slug', field: 'slug' },
                  { title: 'Name', field: 'name' },
                ]}
              />
            )}
          </Loadable>
          <Typography variant="body2">
            Membership is managed in Keycloak; the platform reads it from the
            token.
          </Typography>
        </Grid>
      </Grid>
    </Content>
  );
};
