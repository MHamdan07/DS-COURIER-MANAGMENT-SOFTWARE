import { Component, type ErrorInfo, type ReactNode } from 'react';
import { NotConnected } from './NotConnected';
import { EmptyState } from '@/components/ui/EmptyState';
import { isPermissionError } from '@/lib/errorUtils';

interface Props {
  children: ReactNode;
  fallback?: ReactNode;
}

interface State {
  hasError: boolean;
  error?: Error;
}

/**
 * Catches runtime crashes in child components and renders appropriate fallback.
 */
export class ErrorBoundary extends Component<Props, State> {
  public state: State = {
    hasError: false,
  };

  public static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  public componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.warn('[Page ErrorBoundary caught error]:', error, errorInfo);
  }

  public render() {
    if (this.state.hasError) {
      if (isPermissionError(this.state.error)) {
        return (
          <div className="p-10">
            <EmptyState
              title="You don't have access to this area"
              description="Ask an administrator to grant the required permission."
            />
          </div>
        );
      }
      return this.props.fallback ?? <NotConnected />;
    }

    return this.props.children;
  }
}
