import { useEffect, useState } from 'react';
import { Settings2, Split } from 'lucide-react';
import { getAppSettings, updateAppSettings } from '../api/client';
import { useNotification } from '../hooks';
import { Card, CardContent, CardHeader, CardTitle } from '../components/ui/card';

export function Settings() {
  const { success, error: notifyError } = useNotification();
  const [splitsEnabled, setSplitsEnabled] = useState(true);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    getAppSettings()
      .then((settings) => setSplitsEnabled(settings.transaction_splits_enabled))
      .catch(() => notifyError('Could not load application settings'))
      .finally(() => setLoading(false));
  }, []);

  const setTransactionSplits = async (enabled: boolean) => {
    const previous = splitsEnabled;
    setSplitsEnabled(enabled);
    setSaving(true);
    try {
      const settings = await updateAppSettings({ transaction_splits_enabled: enabled });
      setSplitsEnabled(settings.transaction_splits_enabled);
      success(`Transaction splitting ${enabled ? 'enabled' : 'disabled'}`);
    } catch (err) {
      setSplitsEnabled(previous);
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      notifyError(detail || 'Could not update transaction splitting');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-4 md:p-6">
      <header>
        <h1 className="text-2xl font-bold tracking-tight">Settings</h1>
        <p className="mt-1 text-sm text-muted-foreground">Manage application features and defaults.</p>
      </header>

      <Card>
        <CardHeader className="border-b">
          <CardTitle className="flex items-center gap-2 text-lg">
            <Settings2 className="h-5 w-5 text-primary" />
            Feature settings
          </CardTitle>
        </CardHeader>
        <CardContent className="divide-y">
          <label className="flex cursor-pointer items-start justify-between gap-5 py-5">
            <span className="flex items-start gap-3">
              <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary/10 text-primary">
                <Split className="h-4 w-4" />
              </span>
              <span>
                <span className="block text-sm font-semibold">Transaction splitting</span>
                <span className="mt-1 block max-w-xl text-sm text-muted-foreground">
                  Let users allocate one bank transaction across categories, such as salary and bank charges. Turning this off keeps existing splits in reports but prevents users from creating or changing splits.
                </span>
                <span className="mt-2 block text-xs font-medium text-muted-foreground">
                  {loading ? 'Loading setting…' : saving ? 'Saving…' : splitsEnabled ? 'Enabled' : 'Disabled'}
                </span>
              </span>
            </span>
            <input
              type="checkbox"
              role="switch"
              aria-label="Enable transaction splitting"
              checked={splitsEnabled}
              disabled={loading || saving}
              onChange={(event) => { void setTransactionSplits(event.target.checked); }}
              className="mt-1 h-5 w-9 shrink-0 cursor-pointer accent-primary disabled:cursor-wait"
            />
          </label>
        </CardContent>
      </Card>
    </div>
  );
}
