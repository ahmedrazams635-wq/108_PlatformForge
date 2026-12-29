import { createApp } from '@backstage/frontend-defaults';
import catalogPlugin from '@backstage/plugin-catalog/alpha';
import { navModule } from './modules/nav';
import { platformForgePlugin, signInModule } from './modules/platformforge';

export default createApp({
  features: [catalogPlugin, platformForgePlugin, signInModule, navModule],
});
