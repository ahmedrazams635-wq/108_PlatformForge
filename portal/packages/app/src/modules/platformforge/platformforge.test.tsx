import { screen } from '@testing-library/react';
import { renderInTestApp } from '@backstage/frontend-test-utils';
import { readResponse } from './api';
import { Loadable } from './common';
import { GitOpsStatus } from './ApplicationPage';
import { ResourcesView } from './ResourcesPanel';
import { TemplatesPage } from './TemplatesPage';

jest.mock('./api', () => ({
  ...jest.requireActual('./api'),
  usePlatformApi: () => jest.fn(),
  useResource: () => ({
    loading: false,
    reload: jest.fn(),
    data: [
      {
        id: 'node-service',
        title: 'Node.js service',
        description: 'HTTP service',
        version: '1.0.0',
        parameters: {
          log_level: { type: 'string', default: 'INFO', enum: ['INFO'] },
        },
      },
    ],
  }),
}));

const response = (status: number, body: () => Promise<unknown>) =>
  ({ status, ok: status < 400, json: body } as unknown as Response);

describe('API responses', () => {
  it('surfaces the message the API sends', async () => {
    await expect(
      readResponse(
        response(403, async () => ({ error: { message: 'not your team' } })),
      ),
    ).rejects.toThrow('not your team');
  });

  it('copes with a reply that is not JSON', async () => {
    await expect(
      readResponse(
        response(502, async () => {
          throw new SyntaxError('bad');
        }),
      ),
    ).rejects.toThrow('HTTP 502');
  });
});

describe('platform views', () => {
  it('shows why something could not load', async () => {
    renderInTestApp(
      <Loadable resource={{ loading: false, error: new Error('API down') }}>
        {() => null}
      </Loadable>,
    );
    expect(await screen.findByText(/API down/)).toBeInTheDocument();
  });

  it('shows an empty state instead of a blank table', async () => {
    renderInTestApp(
      <Loadable
        resource={{ loading: false, data: [] as string[] }}
        empty={d => !d.length}
        emptyTitle="Nothing to show"
      >
        {() => null}
      </Loadable>,
    );
    expect(await screen.findByText('Nothing to show')).toBeInTheDocument();
  });

  it('reports drift from Git', async () => {
    renderInTestApp(
      <GitOpsStatus
        status={{
          available: true,
          sync: 'OutOfSync',
          health: 'Healthy',
          drifted: ['Deployment/payments-api'],
        }}
      />,
    );
    expect(
      await screen.findByText(/Drift from Git: Deployment\/payments-api/),
    ).toBeInTheDocument();
  });

  it('does not invent usage when the cluster has none', async () => {
    renderInTestApp(
      <ResourcesView
        data={{
          available: true,
          usage: { available: false, reason: 'no metrics yet' },
        }}
      />,
    );
    expect(await screen.findByText(/no metrics yet/)).toBeInTheDocument();
  });

  it('offers approved templates', async () => {
    renderInTestApp(<TemplatesPage />);
    expect(await screen.findByText('Node.js service')).toBeInTheDocument();
    expect(screen.getByText('Use this template')).toBeInTheDocument();
  });
});
