import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { RouterProvider, createMemoryRouter } from 'react-router-dom';
import { LoginPage } from '../pages/login/LoginPage';

describe('Login page', () => {
  it('renders one card per role', () => {
    const router = createMemoryRouter([{ path: '/login', element: <LoginPage /> }], { initialEntries: ['/login'] });
    render(<RouterProvider router={router} />);
    expect(screen.getByRole('heading', { level: 1, name: /choose a role/i })).toBeInTheDocument();
    for (const role of ['Investigating Officer', 'Station House Officer', 'Court Clerk', 'Forensic Analyst', 'Auditor']) {
      expect(screen.getByRole('button', { name: new RegExp(`Sign in as ${role}`) })).toBeInTheDocument();
    }
  });
});
