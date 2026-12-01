import React from 'react';
import { useBackendRole } from '../../api/session';
import type { BackendRoleName } from '../../types';
import { ForbiddenPage } from '../../pages/common/ForbiddenPage';

interface LiveRoleGuardProps {
  allow: (role: BackendRoleName) => boolean;
  children: React.ReactNode;
}

/** Live mode: a 403 page when the account's real backend role (which can be ADMIN) may not open this route. */
export const LiveRoleGuard: React.FC<LiveRoleGuardProps> = ({ allow, children }) => {
  const role = useBackendRole();
  if (!allow(role)) return <ForbiddenPage />;
  return <>{children}</>;
};
