import { Component, type ErrorInfo, type ReactNode } from "react";
import { Button, Card, CardContent } from "@/components/ui/Primitives";

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, message: "" };

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, message: error.message };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("UI ErrorBoundary caught error:", error, info);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex min-h-screen items-center justify-center p-6">
          <Card className="max-w-md">
            <CardContent className="space-y-3 p-6 text-center">
              <h2 className="text-lg font-bold">Something went wrong</h2>
              <p className="text-xs text-muted-foreground">{this.state.message}</p>
              <Button onClick={() => window.location.reload()}>Reload Application</Button>
            </CardContent>
          </Card>
        </div>
      );
    }
    return this.props.children;
  }
}
