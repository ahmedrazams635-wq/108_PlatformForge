import { createBackendModule } from '@backstage/backend-plugin-api';
import { oidcAuthenticator } from '@backstage/plugin-auth-backend-module-oidc-provider';
import {
  authProvidersExtensionPoint,
  createOAuthProviderFactory,
} from '@backstage/plugin-auth-node';
import {
  stringifyEntityRef,
  DEFAULT_NAMESPACE,
} from '@backstage/catalog-model';

/**
 * Signs users in through the company OIDC provider. Portal identity controls what is
 * shown; the platform API independently verifies the token and enforces access.
 */
export const oidcSignIn = createBackendModule({
  pluginId: 'auth',
  moduleId: 'platformforge-oidc',
  register(env) {
    env.registerInit({
      deps: { providers: authProvidersExtensionPoint },
      async init({ providers }) {
        providers.registerProvider({
          providerId: 'oidc',
          factory: createOAuthProviderFactory({
            authenticator: oidcAuthenticator,
            async signInResolver(info, ctx) {
              const claims = info.result.fullProfile.userinfo;
              const username = claims.preferred_username;
              if (!username || !/^[a-zA-Z0-9._-]{1,63}$/.test(username)) {
                throw new Error(
                  'The identity provider sent no usable username',
                );
              }
              const userRef = stringifyEntityRef({
                kind: 'User',
                namespace: DEFAULT_NAMESPACE,
                name: username,
              });
              return ctx.issueToken({
                claims: { sub: userRef, ent: [userRef] },
              });
            },
          }),
        });
      },
    });
  },
});
