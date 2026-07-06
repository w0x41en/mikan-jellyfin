import { render, screen } from '@testing-library/react';
import { expect, test } from 'vitest';
import App from './App';

test('shows password-only admin login before authentication', async () => {
  localStorage.clear();
  render(<App />);

  expect(await screen.findByRole('heading', { name: /anime rss jellyfin 控制台/i })).toBeInTheDocument();
  expect(screen.getByLabelText(/管理员密码/i)).toBeInTheDocument();
});
