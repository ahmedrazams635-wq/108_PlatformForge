import { Route, Routes, useLocation } from 'react-router-dom';
import { Content, Link } from '@backstage/core-components';
import Box from '@material-ui/core/Box';
import { OverviewPage } from './OverviewPage';
import { ApplicationsPage } from './ApplicationsPage';
import { ApplicationPage } from './ApplicationPage';
import { RequestsPage } from './RequestsPage';
import { TemplatesPage } from './TemplatesPage';
import { TeamsPage } from './TeamsPage';
import { AuditPage } from './AuditPage';

const TABS = [
  ['/platform', 'Overview'],
  ['/platform/templates', 'Templates'],
  ['/platform/applications', 'Applications and environments'],
  ['/platform/requests', 'Requests'],
  ['/platform/teams', 'Teams'],
  ['/platform/audit', 'Audit log'],
];

export const Router = () => {
  const { pathname } = useLocation();
  return (
    <>
      <Content>
        <nav>
          {TABS.map(([to, label]) => (
            <Box
              component="span"
              mr={3}
              key={to}
              fontWeight={pathname === to ? 700 : 400}
            >
              <Link to={to}>{label}</Link>
            </Box>
          ))}
        </nav>
      </Content>
      <Routes>
        <Route path="/" element={<OverviewPage />} />
        <Route path="applications" element={<ApplicationsPage />} />
        <Route path="applications/:id" element={<ApplicationPage />} />
        <Route path="requests" element={<RequestsPage />} />
        <Route path="templates" element={<TemplatesPage />} />
        <Route path="teams" element={<TeamsPage />} />
        <Route path="audit" element={<AuditPage />} />
      </Routes>
    </>
  );
};
