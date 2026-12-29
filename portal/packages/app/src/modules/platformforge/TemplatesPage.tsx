import { Content, InfoCard, LinkButton } from '@backstage/core-components';
import Grid from '@material-ui/core/Grid';
import Typography from '@material-ui/core/Typography';
import { Template, useResource } from './api';
import { Loadable } from './common';

export const TemplatesPage = () => {
  const templates = useResource<Template[]>('/templates');
  return (
    <Content>
      <Loadable
        resource={templates}
        empty={d => d.length === 0}
        emptyTitle="No approved templates"
      >
        {data => (
          <Grid container spacing={3}>
            {data.map(t => (
              <Grid item xs={12} md={4} key={t.id}>
                <InfoCard title={t.title} subheader={`Version ${t.version}`}>
                  <Typography paragraph>{t.description}</Typography>
                  <Typography variant="subtitle2">Parameters</Typography>
                  {Object.entries(t.parameters).map(([name, spec]) => (
                    <Typography key={name} variant="body2">
                      {name}: {spec.enum?.join(', ') ?? spec.type}
                      {spec.default !== undefined &&
                        ` (default ${spec.default})`}
                    </Typography>
                  ))}
                  <LinkButton
                    color="primary"
                    variant="contained"
                    to={`/platform/applications?template=${t.id}`}
                  >
                    Use this template
                  </LinkButton>
                </InfoCard>
              </Grid>
            ))}
          </Grid>
        )}
      </Loadable>
    </Content>
  );
};
