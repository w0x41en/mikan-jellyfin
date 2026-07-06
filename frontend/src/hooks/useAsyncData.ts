import { useCallback, useEffect, useRef, useState } from 'react';

interface AsyncDataOptions<T> {
  load: () => Promise<T>;
  initial: T;
  immediate?: boolean;
}

export interface AsyncDataState<T> {
  data: T;
  loading: boolean;
  refreshing: boolean;
  error?: string;
  refresh: () => Promise<void>;
}

function toMessage(error: unknown) {
  if (error instanceof Error) {
    return error.message;
  }
  return '后端请求失败';
}

export function useAsyncData<T>({ load, initial, immediate = true }: AsyncDataOptions<T>): AsyncDataState<T> {
  const optionsRef = useRef({ load, initial });
  const [data, setData] = useState<T>(initial);
  const [pending, setPending] = useState(immediate);
  const [hasResolved, setHasResolved] = useState(false);
  const [error, setError] = useState<string | undefined>();
  const requestId = useRef(0);
  optionsRef.current = { load, initial };

  const refresh = useCallback(async () => {
    const currentRequest = requestId.current + 1;
    const options = optionsRef.current;
    requestId.current = currentRequest;
    setPending(true);
    setError(undefined);

    try {
      const response = await options.load();
      if (requestId.current !== currentRequest) {
        return;
      }
      setData(response);
    } catch (caught) {
      if (requestId.current !== currentRequest) {
        return;
      }
      setError(toMessage(caught));
    } finally {
      if (requestId.current === currentRequest) {
        setHasResolved(true);
        setPending(false);
      }
    }
  }, []);

  useEffect(() => {
    if (immediate) {
      void refresh();
    }
  }, [immediate, load, refresh]);

  return { data, loading: pending && !hasResolved, refreshing: pending && hasResolved, error, refresh };
}
