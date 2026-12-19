import { AlertTriangle, Info } from 'lucide-react';
import { Button } from './ui/button';
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from './ui/dialog';

interface ConfirmDialogProps {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  cancelLabel?: string;
  variant?: 'destructive' | 'default';
  loading?: boolean;
  /** Shown on the confirm button while loading. */
  loadingLabel?: string;
  /** A notice has nothing to cancel, only to acknowledge. */
  hideCancel?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = 'Confirm',
  cancelLabel = 'Cancel',
  variant = 'destructive',
  loading = false,
  loadingLabel = 'Working…',
  hideCancel = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  return (
    <Dialog open={open} onOpenChange={(o) => { if (!o) onCancel(); }}>
      <DialogContent className="w-[calc(100%-2rem)] max-w-md gap-5 rounded-2xl border-border/60 bg-card shadow-2xl sm:rounded-2xl">
        <div className="flex items-start gap-4 pr-6">
          <div className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full ${variant === 'destructive' ? 'bg-destructive/10 text-destructive' : 'bg-primary/10 text-primary'}`}>
            {variant === 'destructive' ? <AlertTriangle className="h-5 w-5" /> : <Info className="h-5 w-5" />}
          </div>
          <DialogHeader className="space-y-2 text-left">
            <DialogTitle className="leading-6">{title}</DialogTitle>
            <DialogDescription className="whitespace-pre-line leading-relaxed">{description}</DialogDescription>
          </DialogHeader>
        </div>
        <DialogFooter className="gap-2 sm:space-x-0">
          {!hideCancel && (
            <Button variant="outline" onClick={onCancel} disabled={loading}>
              {cancelLabel}
            </Button>
          )}
          <Button variant={variant} onClick={onConfirm} disabled={loading}>
            {loading ? loadingLabel : confirmLabel}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
