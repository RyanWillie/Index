import { useEffect, useMemo, useState } from 'react'
import { useProjectStore } from '../stores/projectStore'

export default function RuntimeSelector() {
  const {
    runtimeSelectionRequired,
    runtimeProviders,
    defaultRuntimeProvider,
    runtimeError,
    loadRuntimeProviders,
    setDefaultRuntimeProvider,
  } = useProjectStore()

  const [selected, setSelected] = useState<string>('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    void loadRuntimeProviders()
  }, [loadRuntimeProviders])

  const availableProviders = useMemo(
    () => runtimeProviders.filter((provider) => provider.available),
    [runtimeProviders]
  )

  useEffect(() => {
    if (selected) return
    if (defaultRuntimeProvider) {
      setSelected(defaultRuntimeProvider)
      return
    }
    if (availableProviders.length > 0) {
      setSelected(availableProviders[0].id)
    }
  }, [defaultRuntimeProvider, availableProviders, selected])

  if (!runtimeSelectionRequired) return null

  const onSubmit = async () => {
    if (!selected) return
    try {
      setSaving(true)
      setError(null)
      await setDefaultRuntimeProvider(selected)
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="absolute inset-0 z-50 bg-obsidian/75 backdrop-blur-sm flex items-center justify-center p-6">
      <div className="w-full max-w-xl bg-surface border border-border rounded-lg shadow-2xl p-5">
        <div className="text-[11px] uppercase tracking-[0.14em] text-copper font-semibold">
          Runtime Setup
        </div>
        <h2 className="mt-2 text-base text-cream font-medium">
          Select your terminal runtime provider
        </h2>
        <p className="mt-2 text-[12px] text-cream-dim leading-relaxed">
          Architecture chat and synthesis use a persistent terminal session with read-only planning mode.
        </p>

        <div className="mt-4 space-y-2">
          {runtimeProviders.map((provider) => (
            <label
              key={provider.id}
              className={`flex items-start gap-3 rounded-md border px-3 py-2 ${
                provider.available
                  ? 'border-border/70 bg-surface-light'
                  : 'border-danger/25 bg-danger/5 opacity-80'
              }`}
            >
              <input
                type="radio"
                className="mt-0.5"
                name="runtime-provider"
                value={provider.id}
                checked={selected === provider.id}
                onChange={() => setSelected(provider.id)}
                disabled={!provider.available || saving}
              />
              <div>
                <div className="text-[12px] text-cream">{provider.label}</div>
                {provider.binary_path && (
                  <div className="text-[10px] text-cream-faint font-mono mt-0.5">
                    {provider.binary_path}
                  </div>
                )}
                {!provider.available && (
                  <div className="text-[10px] text-danger mt-0.5">
                    {provider.reason || 'Provider unavailable'}
                  </div>
                )}
              </div>
            </label>
          ))}
        </div>

        {(error || runtimeError) && (
          <div className="mt-3 text-[11px] text-danger bg-danger/10 border border-danger/20 rounded px-2 py-1.5">
            {error || runtimeError}
          </div>
        )}

        <div className="mt-5 flex justify-end">
          <button
            onClick={onSubmit}
            disabled={!selected || saving || availableProviders.length === 0}
            className="px-3 py-1.5 rounded text-[11px] font-medium border border-copper/30 bg-copper/15 text-copper hover:bg-copper/25 disabled:opacity-40 disabled:cursor-not-allowed"
          >
            {saving ? 'Saving...' : 'Use Provider'}
          </button>
        </div>
      </div>
    </div>
  )
}
