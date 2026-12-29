import {
  createFrontendPlugin,
  PageBlueprint,
} from '@backstage/frontend-plugin-api';
import CloudIcon from '@material-ui/icons/Cloud';

const page = PageBlueprint.make({
  params: {
    path: '/platform',
    title: 'Platform',
    icon: <CloudIcon />,
    loader: () => import('./Router').then(m => <m.Router />),
  },
});

export const platformForgePlugin = createFrontendPlugin({
  pluginId: 'platformforge',
  extensions: [page],
});

export { signInModule } from './auth';
