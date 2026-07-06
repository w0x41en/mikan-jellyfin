import { ChevronDown } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import type { ServiceHealth } from '../api/types';
import { serviceStatusLabel } from '../utils/labels';

interface SystemHealthProps {
  services: ServiceHealth[];
}

type Tone = 'good' | 'warn' | 'bad';

function dotTone(status: ServiceHealth['status']): Tone {
  if (status === 'online') {
    return 'good';
  }
  if (status === 'degraded') {
    return 'warn';
  }
  return 'bad';
}

function aggregate(services: ServiceHealth[]): { tone: Tone; label: string } {
  const offline = services.filter((item) => item.status === 'offline');
  const degraded = services.filter((item) => item.status === 'degraded');

  if (offline.length) {
    return { tone: 'bad', label: `${offline.length} 项离线` };
  }
  if (degraded.length) {
    return { tone: 'warn', label: `${degraded.length} 项异常` };
  }
  return { tone: 'good', label: '系统正常' };
}

export function SystemHealth({ services }: SystemHealthProps) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const summary = aggregate(services);

  useEffect(() => {
    if (!open) {
      return undefined;
    }

    function onClick(event: MouseEvent) {
      if (ref.current && !ref.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }

    function onKey(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setOpen(false);
      }
    }

    window.addEventListener('mousedown', onClick);
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('mousedown', onClick);
      window.removeEventListener('keydown', onKey);
    };
  }, [open]);

  return (
    <div className="health-indicator" ref={ref}>
      <button
        className="health-trigger"
        type="button"
        onClick={() => setOpen((value) => !value)}
        aria-expanded={open}
        aria-label={`系统健康：${summary.label}`}
      >
        <span className={`health-dot health-dot--${summary.tone}`} aria-hidden="true" />
        <span>{summary.label}</span>
        <ChevronDown size={15} />
      </button>

      {open ? (
        <div className="health-popover" role="menu">
          <p className="health-popover-title">服务健康</p>
          {services.map((item) => (
            <div className="health-popover-row" key={item.id}>
              <span className={`health-dot health-dot--${dotTone(item.status)}`} aria-hidden="true" />
              <div>
                <strong>{item.name}</strong>
              </div>
              <small>{serviceStatusLabel(item.status)}</small>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}
