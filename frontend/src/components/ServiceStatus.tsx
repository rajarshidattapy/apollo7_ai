"use client";

import { useEffect, useState } from "react";
import { checkBackendHealth, checkGenAIHealth } from "@/lib/api";

type ServiceState = "loading" | "online" | "offline";

export function ServiceStatus() {
  const [backend, setBackend] = useState<ServiceState>("loading");
  const [genai, setGenai] = useState<ServiceState>("loading");

  useEffect(() => {
    checkBackendHealth()
      .then(() => setBackend("online"))
      .catch(() => setBackend("offline"));

    checkGenAIHealth()
      .then(() => setGenai("online"))
      .catch(() => setGenai("offline"));
  }, []);

  const services = [
    { name: "Backend API", port: "8000", status: backend },
    { name: "GenAI Microservice", port: "8001", status: genai },
    { name: "Frontend", port: "3000", status: "online" as ServiceState },
  ];

  return (
    <section className="mb-16">
      <h2 className="mb-4 text-sm font-medium uppercase tracking-wider text-zinc-500">
        Service Status
      </h2>
      <div className="grid gap-3 sm:grid-cols-3">
        {services.map((service) => (
          <div
            key={service.name}
            className="flex items-center justify-between rounded-xl border border-pocket-border bg-pocket-card p-4"
          >
            <div>
              <p className="font-medium text-white">{service.name}</p>
              <p className="text-sm text-zinc-500">localhost:{service.port}</p>
            </div>
            <StatusBadge status={service.status} />
          </div>
        ))}
      </div>
    </section>
  );
}

function StatusBadge({ status }: { status: ServiceState }) {
  const config = {
    loading: { color: "bg-yellow-400", label: "Checking..." },
    online: { color: "bg-green-400", label: "Online" },
    offline: { color: "bg-arena-sun", label: "Offline" },
  };

  const { color, label } = config[status];

  return (
    <div className="flex items-center gap-2">
      <span className={`h-2 w-2 rounded-full ${color} ${status === "loading" ? "animate-pulse" : ""}`} />
      <span className="text-xs text-zinc-400">{label}</span>
    </div>
  );
}
