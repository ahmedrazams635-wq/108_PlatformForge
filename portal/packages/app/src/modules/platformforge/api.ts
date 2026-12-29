import { useCallback, useEffect, useState } from 'react';
import { configApiRef, useApi } from '@backstage/frontend-plugin-api';
import { oidcAuthApiRef } from './auth';

export type Environment = {
  id: string;
  application: string;
  team: string;
  tier: 'development' | 'staging' | 'production';
  namespace: string;
  size: string;
  status: string;
  execution_mode: string | null;
};
export type Application = {
  id: string;
  name: string;
  description: string;
  team: string;
  template_id: string;
  template_version: string;
  parameters: Record<string, string>;
  environments: Environment[];
};
export type ProvisioningRequest = {
  id: string;
  application: string;
  tier: string;
  namespace: string;
  status: string;
  attempts: number;
  error: string | null;
  plan_hash: string | null;
  plan: {
    mode: string;
    changes: { address: string; actions: string[] }[];
  } | null;
  created_at: string;
  logs?: { ts: string; level: string; message: string }[];
};
export type Deployment = {
  id: string;
  kind: string;
  image_tag: string;
  git_revision: string;
  created_at: string;
};
export type Page<T> = { items: T[]; total: number };
export type Parameter = { type: string; default?: string; enum?: string[] };
export type Template = {
  id: string;
  title: string;
  description: string;
  version: string;
  parameters: Record<string, Parameter>;
};
export type Me = { teams: string[]; roles: string[] };
export type SyncStatus = {
  available: boolean;
  reason?: string;
  sync?: string;
  health?: string;
  revision?: string | null;
  message?: string | null;
  drifted?: string[];
  history?: { id: number; revision: string; deployed_at: string }[];
};
export type Resources = {
  available: boolean;
  reason?: string;
  deployments?: {
    name: string;
    desired: number;
    ready: number;
    image: string;
  }[];
  pods?: { name: string; phase: string; ready: boolean; restarts: number }[];
  quota?: {
    hard: Record<string, string>;
    used: Record<string, string>;
  }[];
  autoscalers?: {
    name: string;
    min: number;
    max: number;
    current: number;
  }[];
  usage?: {
    available: boolean;
    reason?: string;
    cpu_millicores?: number;
    memory_mib?: number;
  };
};

export type Api = <T>(path: string, body?: unknown) => Promise<T>;

/** Turns a response into data, or an error a person can act on. */
export async function readResponse<T>(response: Response): Promise<T> {
  let data: any;
  try {
    data = await response.json();
  } catch {
    // A proxy or crash can answer with something that is not JSON.
    throw new Error(`The platform API returned HTTP ${response.status}`);
  }
  if (!response.ok) {
    throw new Error(data?.error?.message ?? `HTTP ${response.status}`);
  }
  return data as T;
}

/** Calls the platform API as the signed-in user; the API does all authorisation. */
export function usePlatformApi(): Api {
  const config = useApi(configApiRef);
  const auth = useApi(oidcAuthApiRef);
  return useCallback(
    async <T>(path: string, body?: unknown): Promise<T> => {
      const token = await auth.getAccessToken();
      let response: Response;
      try {
        response = await fetch(
          `${config.getString('platformforge.apiUrl')}${path}`,
          {
            method: body === undefined ? 'GET' : 'POST',
            headers: {
              Authorization: `Bearer ${token}`,
              'Content-Type': 'application/json',
            },
            body: body === undefined ? undefined : JSON.stringify(body),
          },
        );
      } catch {
        throw new Error('The platform API cannot be reached');
      }
      return readResponse<T>(response);
    },
    [config, auth],
  );
}

/** Loads a resource, optionally polling, and exposes a manual reload. */
export function useResource<T>(path: string, pollMs?: number) {
  const api = usePlatformApi();
  const [state, setState] = useState<{ data?: T; error?: Error }>({});
  const reload = useCallback(
    () =>
      api<T>(path).then(
        data => setState({ data }),
        error => setState(previous => ({ data: previous.data, error })),
      ),
    [api, path],
  );
  useEffect(() => {
    setState({});
    reload();
    if (!pollMs) return undefined;
    const timer = setInterval(reload, pollMs);
    return () => clearInterval(timer);
  }, [reload, pollMs]);
  return { ...state, loading: !state.data && !state.error, reload };
}
