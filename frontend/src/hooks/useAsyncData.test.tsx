import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { act } from 'react';
import { expect, test, vi } from 'vitest';
import { DataState } from '../components/DataState';
import { useAsyncData } from './useAsyncData';

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((promiseResolve, promiseReject) => {
    resolve = promiseResolve;
    reject = promiseReject;
  });

  return { promise, resolve, reject };
}

interface HarnessProps {
  load: () => Promise<string[]>;
}

function Harness({ load }: HarnessProps) {
  const state = useAsyncData<string[]>({
    load,
    initial: [],
  });

  return (
    <div>
      <DataState
        loading={state.loading}
        error={state.error}
        empty={state.data.length === 0}
        emptyTitle="暂无数据"
        onRetry={() => void state.refresh()}
      >
        <span data-testid="items">{state.data.join(',')}</span>
        <span data-testid="refreshing">{String(state.refreshing)}</span>
      </DataState>
      <button type="button" onClick={() => void state.refresh()}>
        刷新
      </button>
    </div>
  );
}

test('keeps the blocking loader for the initial request only', async () => {
  const first = deferred<string[]>();
  const load = vi.fn(() => first.promise);

  render(<Harness load={load} />);

  expect(screen.getByRole('status')).toHaveTextContent(/加载中/i);

  await act(async () => {
    first.resolve(['one']);
    await first.promise;
  });

  expect(screen.getByTestId('items')).toHaveTextContent('one');
  expect(screen.queryByText('正在获取最新数据。')).not.toBeInTheDocument();

  await waitFor(() => expect(load).toHaveBeenCalledTimes(1));
});

test('keeps current content visible during refresh', async () => {
  const first = deferred<string[]>();
  const second = deferred<string[]>();
  const load = vi.fn().mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise);

  render(<Harness load={load} />);

  await act(async () => {
    first.resolve(['one']);
    await first.promise;
  });

  fireEvent.click(screen.getByRole('button', { name: '刷新' }));

  expect(load).toHaveBeenCalledTimes(2);
  expect(screen.getByTestId('items')).toHaveTextContent('one');
  expect(screen.getByTestId('refreshing')).toHaveTextContent('true');
  expect(screen.queryByText('正在获取最新数据。')).not.toBeInTheDocument();

  await act(async () => {
    second.resolve(['two']);
    await second.promise;
  });

  expect(screen.getByTestId('items')).toHaveTextContent('two');
  expect(screen.getByTestId('refreshing')).toHaveTextContent('false');
});

test('shows an error box with retry after a refresh error', async () => {
  const first = deferred<string[]>();
  const second = deferred<string[]>();
  const load = vi.fn().mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise);

  render(<Harness load={load} />);

  await act(async () => {
    first.resolve(['one']);
    await first.promise;
  });

  fireEvent.click(screen.getByRole('button', { name: '刷新' }));

  await act(async () => {
    second.reject(new Error('后端不可用'));
    await second.promise.catch(() => undefined);
  });

  expect(screen.getByRole('alert')).toHaveTextContent('加载失败');
  expect(screen.getByText('后端不可用')).toBeInTheDocument();
  expect(screen.queryByTestId('items')).not.toBeInTheDocument();
});
