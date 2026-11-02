import React from 'react';
import { useSessionStore } from '../../store/sessionStore';
import type { Role } from '../../types';
import { ForbiddenPage } from '../../pages/common/ForbiddenPage';

interface RoleGuardProps {
  allow: (role: Role) => boolean;
  children: React.ReactNode;
}

/** Renders a 403 page when the current role may not open this route. */
export const RoleGuard: React.FC<RoleGuardProps> = ({ allow, children }) => {
  const role = useSessionStore((s) => s.currentUser.role);
  if (!allow(role)) return <ForbiddenPage />;
  return <>{children}</>;
};
