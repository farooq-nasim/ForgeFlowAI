import { useEffect, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { CheckCircle2, Loader2, Settings2 } from "lucide-react";
import { toast } from "sonner";

import { GlassPanel } from "@/components/meridian/GlassPanel";
import { MissionHeader } from "@/components/meridian/MissionHeader";
import { setupApi } from "@/lib/api";

type SetupForm = {
  project_name: string;
  llm: {
    provider: string;
    model: string;
    ollama_base_url: string;
    temperature: number;
    openai_api_key?: string;
    anthropic_api_key?: string;
    azure_openai_api_key?: string;
    azure_openai_endpoint?: string;
    azure_openai_api_version?: string;
  };
  lakehouse: {
    mode: string;
    warehouse_path: string;
    catalog_path: string;
    catalog_name: string;
    object_store: string;
    s3_bucket?: string;
    s3_region?: string;
    s3_access_key_id?: string;
    s3_secret_access_key?: string;
    s3_endpoint_url?: string;
  };
  notes: Record<string, unknown>;
};

const EMPTY_FORM: SetupForm = {
  project_name: "MeridianFlowAI",
  llm: {
    provider: "ollama",
    model: "qwen2.5:7b",
    ollama_base_url: "http://localhost:11434",
    temperature: 0.1,
    openai_api_key: "",
    anthropic_api_key: "",
    azure_openai_api_key: "",
    azure_openai_endpoint: "",
    azure_openai_api_version: "2024-02-15-preview",
  },
  lakehouse: {
    mode: "on_prem",
    warehouse_path: "",
    catalog_path: "",
    catalog_name: "default",
    object_store: "local",
    s3_bucket: "",
    s3_region: "",
    s3_access_key_id: "",
    s3_secret_access_key: "",
    s3_endpoint_url: "",
  },
  notes: {},
};

export function Setup() {
  const [form, setForm] = useState<SetupForm>(EMPTY_FORM);
  const [validation, setValidation] = useState<Record<string, unknown> | null>(null);
  const [initialized, setInitialized] = useState(false);

  const cfgQ = useQuery({
    queryKey: ["setup-config"],
    queryFn: () =>
      setupApi.getConfig().then((r) => {
        const data = (r.data as { config: SetupForm; providers: string[]; ollama_models: string[] }) ?? {
          config: EMPTY_FORM,
          providers: ["ollama"],
          ollama_models: [],
        };
        return data;
      }),
  });

  useEffect(() => {
    if (!initialized && cfgQ.data?.config) {
      setForm((prev) => ({ ...prev, ...cfgQ.data.config }));
      setInitialized(true);
    }
  }, [cfgQ.data, initialized]);

  const saveMut = useMutation({
    mutationFn: () => setupApi.saveConfig(form),
    onSuccess: () => toast.success("Setup configuration saved"),
    onError: () => toast.error("Failed to save setup configuration"),
  });

  const validateMut = useMutation({
    mutationFn: () => setupApi.validateConfig(form),
    onSuccess: (res) => {
      const d = res.data as Record<string, unknown>;
      setValidation(d);
      if (d.ok) toast.success("Setup validation passed");
      else toast.warning("Setup validation has issues");
    },
    onError: () => toast.error("Validation failed"),
  });

  const providers = cfgQ.data?.providers ?? ["ollama", "openai", "anthropic", "azure_openai"];
  const ollamaModels = cfgQ.data?.ollama_models ?? [];
  const busy = saveMut.isPending || validateMut.isPending || cfgQ.isLoading;

  const inputCls =
    "w-full rounded-lg border border-border-m bg-white/5 px-3 py-2 text-sm font-mono text-foreground/90 placeholder:text-muted-foreground/30 focus:outline-none focus:border-cyan-glow/40";

  return (
    <div className="mx-auto flex max-w-4xl flex-col gap-6 p-6">
      <MissionHeader
        title="Platform Setup"
        subtitle="Configure lakehouse and LLM provider for agent execution"
        icon={<Settings2 size={18} className="text-cyan-glow" />}
        stats={[
          { label: "Provider", value: form.llm.provider || "-" },
          { label: "Model", value: form.llm.model || "-" },
          { label: "Mode", value: form.lakehouse.mode || "-" },
        ]}
        chips={["Phase 1 setup", "Lakehouse", "LLM"]}
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <GlassPanel className="space-y-4">
          <h2 className="text-sm font-mono text-foreground/90">LLM Configuration</h2>
          <div className="space-y-2">
            <label className="text-xs font-mono text-muted-foreground/60">Provider</label>
            <select
              className={inputCls}
              value={form.llm.provider}
              onChange={(e) => setForm((s) => ({ ...s, llm: { ...s.llm, provider: e.target.value } }))}
            >
              {providers.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </div>
          <div className="space-y-2">
            <label className="text-xs font-mono text-muted-foreground/60">Model</label>
            <input
              className={inputCls}
              value={form.llm.model}
              onChange={(e) => setForm((s) => ({ ...s, llm: { ...s.llm, model: e.target.value } }))}
              placeholder="qwen2.5:7b or gpt-4o-mini"
            />
            {form.llm.provider === "ollama" && ollamaModels.length > 0 && (
              <div className="flex flex-wrap gap-2 pt-1">
                {ollamaModels.map((m) => (
                  <button
                    key={m}
                    onClick={() => setForm((s) => ({ ...s, llm: { ...s.llm, model: m } }))}
                    className="rounded border border-cyan-glow/25 bg-cyan-glow/10 px-2 py-1 text-xs font-mono text-cyan-glow hover:bg-cyan-glow/20"
                  >
                    {m}
                  </button>
                ))}
              </div>
            )}
          </div>
          {form.llm.provider === "ollama" && (
            <div className="space-y-2">
              <label className="text-xs font-mono text-muted-foreground/60">Ollama Base URL</label>
              <input
                className={inputCls}
                value={form.llm.ollama_base_url}
                onChange={(e) => setForm((s) => ({ ...s, llm: { ...s.llm, ollama_base_url: e.target.value } }))}
                placeholder="http://localhost:11434"
              />
            </div>
          )}
          {form.llm.provider === "openai" && (
            <div className="space-y-2">
              <label className="text-xs font-mono text-muted-foreground/60">OpenAI API Key</label>
              <input
                type="password"
                className={inputCls}
                value={form.llm.openai_api_key ?? ""}
                onChange={(e) => setForm((s) => ({ ...s, llm: { ...s.llm, openai_api_key: e.target.value } }))}
                placeholder="sk-..."
              />
            </div>
          )}
          {form.llm.provider === "anthropic" && (
            <div className="space-y-2">
              <label className="text-xs font-mono text-muted-foreground/60">Anthropic API Key</label>
              <input
                type="password"
                className={inputCls}
                value={form.llm.anthropic_api_key ?? ""}
                onChange={(e) => setForm((s) => ({ ...s, llm: { ...s.llm, anthropic_api_key: e.target.value } }))}
                placeholder="sk-ant-..."
              />
            </div>
          )}
          {form.llm.provider === "azure_openai" && (
            <>
              <div className="space-y-2">
                <label className="text-xs font-mono text-muted-foreground/60">Azure OpenAI API Key</label>
                <input
                  type="password"
                  className={inputCls}
                  value={form.llm.azure_openai_api_key ?? ""}
                  onChange={(e) =>
                    setForm((s) => ({ ...s, llm: { ...s.llm, azure_openai_api_key: e.target.value } }))
                  }
                  placeholder="azure key"
                />
              </div>
              <div className="space-y-2">
                <label className="text-xs font-mono text-muted-foreground/60">Azure Endpoint</label>
                <input
                  className={inputCls}
                  value={form.llm.azure_openai_endpoint ?? ""}
                  onChange={(e) =>
                    setForm((s) => ({ ...s, llm: { ...s.llm, azure_openai_endpoint: e.target.value } }))
                  }
                  placeholder="https://<resource>.openai.azure.com"
                />
              </div>
              <div className="space-y-2">
                <label className="text-xs font-mono text-muted-foreground/60">API Version</label>
                <input
                  className={inputCls}
                  value={form.llm.azure_openai_api_version ?? ""}
                  onChange={(e) =>
                    setForm((s) => ({ ...s, llm: { ...s.llm, azure_openai_api_version: e.target.value } }))
                  }
                  placeholder="2024-02-15-preview"
                />
              </div>
            </>
          )}
          <div className="space-y-2">
            <label className="text-xs font-mono text-muted-foreground/60">Temperature</label>
            <input
              type="number"
              step="0.1"
              min={0}
              max={2}
              className={inputCls}
              value={form.llm.temperature}
              onChange={(e) =>
                setForm((s) => ({ ...s, llm: { ...s.llm, temperature: Number(e.target.value || 0) } }))
              }
            />
          </div>
        </GlassPanel>

        <GlassPanel className="space-y-4">
          <h2 className="text-sm font-mono text-foreground/90">Lakehouse Configuration</h2>
          <div className="space-y-2">
            <label className="text-xs font-mono text-muted-foreground/60">Mode</label>
            <select
              className={inputCls}
              value={form.lakehouse.mode}
              onChange={(e) => setForm((s) => ({ ...s, lakehouse: { ...s.lakehouse, mode: e.target.value } }))}
            >
              <option value="on_prem">on_prem</option>
              <option value="cloud">cloud</option>
            </select>
          </div>
          <div className="space-y-2">
            <label className="text-xs font-mono text-muted-foreground/60">Warehouse Path</label>
            <input
              className={inputCls}
              value={form.lakehouse.warehouse_path}
              onChange={(e) =>
                setForm((s) => ({ ...s, lakehouse: { ...s.lakehouse, warehouse_path: e.target.value } }))
              }
              placeholder="/path/to/lakehouse/warehouse"
            />
          </div>
          <div className="space-y-2">
            <label className="text-xs font-mono text-muted-foreground/60">Catalog Path</label>
            <input
              className={inputCls}
              value={form.lakehouse.catalog_path}
              onChange={(e) =>
                setForm((s) => ({ ...s, lakehouse: { ...s.lakehouse, catalog_path: e.target.value } }))
              }
              placeholder="/path/to/lakehouse/catalog/pyiceberg_catalog.db"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-2">
              <label className="text-xs font-mono text-muted-foreground/60">Catalog Name</label>
              <input
                className={inputCls}
                value={form.lakehouse.catalog_name}
                onChange={(e) =>
                  setForm((s) => ({ ...s, lakehouse: { ...s.lakehouse, catalog_name: e.target.value } }))
                }
              />
            </div>
            <div className="space-y-2">
              <label className="text-xs font-mono text-muted-foreground/60">Object Store</label>
              <select
                className={inputCls}
                value={form.lakehouse.object_store}
                onChange={(e) =>
                  setForm((s) => ({ ...s, lakehouse: { ...s.lakehouse, object_store: e.target.value } }))
                }
              >
                <option value="local">local</option>
                <option value="s3">s3</option>
                <option value="adls">adls</option>
                <option value="gcs">gcs</option>
              </select>
            </div>
          </div>
          {form.lakehouse.object_store === "s3" && (
            <>
              <div className="space-y-2">
                <label className="text-xs font-mono text-muted-foreground/60">S3 Bucket</label>
                <input
                  className={inputCls}
                  value={form.lakehouse.s3_bucket ?? ""}
                  onChange={(e) =>
                    setForm((s) => ({ ...s, lakehouse: { ...s.lakehouse, s3_bucket: e.target.value } }))
                  }
                  placeholder="my-lakehouse-bucket"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-2">
                  <label className="text-xs font-mono text-muted-foreground/60">S3 Region</label>
                  <input
                    className={inputCls}
                    value={form.lakehouse.s3_region ?? ""}
                    onChange={(e) =>
                      setForm((s) => ({ ...s, lakehouse: { ...s.lakehouse, s3_region: e.target.value } }))
                    }
                    placeholder="us-east-1"
                  />
                </div>
                <div className="space-y-2">
                  <label className="text-xs font-mono text-muted-foreground/60">S3 Endpoint (optional)</label>
                  <input
                    className={inputCls}
                    value={form.lakehouse.s3_endpoint_url ?? ""}
                    onChange={(e) =>
                      setForm((s) => ({ ...s, lakehouse: { ...s.lakehouse, s3_endpoint_url: e.target.value } }))
                    }
                    placeholder="https://s3.amazonaws.com"
                  />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-2">
                  <label className="text-xs font-mono text-muted-foreground/60">S3 Access Key ID</label>
                  <input
                    className={inputCls}
                    value={form.lakehouse.s3_access_key_id ?? ""}
                    onChange={(e) =>
                      setForm((s) => ({ ...s, lakehouse: { ...s.lakehouse, s3_access_key_id: e.target.value } }))
                    }
                    placeholder="AKIA..."
                  />
                </div>
                <div className="space-y-2">
                  <label className="text-xs font-mono text-muted-foreground/60">S3 Secret Access Key</label>
                  <input
                    type="password"
                    className={inputCls}
                    value={form.lakehouse.s3_secret_access_key ?? ""}
                    onChange={(e) =>
                      setForm((s) => ({
                        ...s,
                        lakehouse: { ...s.lakehouse, s3_secret_access_key: e.target.value },
                      }))
                    }
                    placeholder="secret"
                  />
                </div>
              </div>
            </>
          )}
        </GlassPanel>
      </div>

      <GlassPanel className="flex flex-wrap items-center gap-3">
        <button
          disabled={busy}
          onClick={() => saveMut.mutate()}
          className="rounded-lg border border-cyan-glow/25 bg-cyan-glow/15 px-4 py-2 text-sm font-mono text-cyan-glow hover:bg-cyan-glow/22 disabled:opacity-50"
        >
          {saveMut.isPending ? "Saving..." : "Save Setup"}
        </button>
        <button
          disabled={busy}
          onClick={() => validateMut.mutate()}
          className="rounded-lg border border-white/20 bg-white/8 px-4 py-2 text-sm font-mono text-foreground/85 hover:bg-white/12 disabled:opacity-50"
        >
          {validateMut.isPending ? "Validating..." : "Validate Setup"}
        </button>
        {busy && <Loader2 size={16} className="animate-spin text-cyan-glow/80" />}
        {validation && (
          <span className="inline-flex items-center gap-1 text-xs font-mono text-foreground/80">
            <CheckCircle2 size={14} className="text-emerald" />
            Validation response captured
          </span>
        )}
      </GlassPanel>

      {validation && (
        <GlassPanel>
          <pre className="overflow-x-auto whitespace-pre-wrap text-xs font-mono text-foreground/75">
            {JSON.stringify(validation, null, 2)}
          </pre>
        </GlassPanel>
      )}
    </div>
  );
}
