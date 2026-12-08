"use client";

import { Handle, Position, type NodeProps, type Node } from "@xyflow/react";
import type { AgentState, WorkflowNodeKind } from "@/lib/mock/dashboard";

export type OrpheusNodeData = {
  label: string;
  kind: WorkflowNodeKind;
  state: AgentState;
  subtitle?: string;
};

export type OrpheusNode = Node<OrpheusNodeData, "orpheus">;

const stateLabel: Record<AgentState, string> = {
  idle: "Idle",
  running: "Running",
  waiting: "Waiting",
  reviewing: "Reviewing",
  completed: "Done",
  failed: "Failed",
};

const handleCls = "!h-2 !w-2 !border-0 !bg-arena-sun";

/** Fan-out / fan-in ports so edges don’t stack on one midpoint. */
function NodeHandles({ kind }: { kind: WorkflowNodeKind }) {
  if (kind === "planning") {
    return (
      <>
        <Handle
          type="target"
          position={Position.Left}
          id="in"
          className={handleCls}
        />
        <Handle
          type="source"
          position={Position.Right}
          id="to-visual"
          className={handleCls}
          style={{ top: "18%" }}
        />
        <Handle
          type="source"
          position={Position.Right}
          id="to-audio"
          className={handleCls}
          style={{ top: "40%" }}
        />
        <Handle
          type="source"
          position={Position.Right}
          id="to-casting"
          className={handleCls}
          style={{ top: "62%" }}
        />
        <Handle
          type="source"
          position={Position.Right}
          id="to-locale"
          className={handleCls}
          style={{ top: "82%" }}
        />
      </>
    );
  }

  if (kind === "director") {
    return (
      <>
        <Handle
          type="target"
          position={Position.Left}
          id="from-visual"
          className={handleCls}
          style={{ top: "18%" }}
        />
        <Handle
          type="target"
          position={Position.Left}
          id="from-audio"
          className={handleCls}
          style={{ top: "40%" }}
        />
        <Handle
          type="target"
          position={Position.Left}
          id="from-casting"
          className={handleCls}
          style={{ top: "62%" }}
        />
        <Handle
          type="target"
          position={Position.Left}
          id="from-locale"
          className={handleCls}
          style={{ top: "82%" }}
        />
        <Handle
          type="source"
          position={Position.Right}
          id="to-critic"
          className={handleCls}
          style={{ top: "32%" }}
        />
        <Handle
          type="source"
          position={Position.Right}
          id="to-assembly"
          className={handleCls}
          style={{ top: "68%" }}
        />
      </>
    );
  }

  if (kind === "critic") {
    return (
      <>
        <Handle
          type="target"
          position={Position.Left}
          id="in"
          className={handleCls}
        />
        <Handle
          type="source"
          position={Position.Right}
          id="to-correction"
          className={handleCls}
        />
      </>
    );
  }

  if (kind === "agent") {
    return (
      <>
        <Handle
          type="target"
          position={Position.Left}
          id="in"
          className={handleCls}
        />
        <Handle
          type="source"
          position={Position.Right}
          id="out"
          className={handleCls}
        />
        <Handle
          type="target"
          position={Position.Top}
          id="from-correction"
          className={handleCls}
        />
      </>
    );
  }

  return (
    <>
      <Handle
        type="target"
        position={Position.Left}
        id="in"
        className={handleCls}
      />
      <Handle
        type="source"
        position={Position.Right}
        id="out"
        className={handleCls}
      />
    </>
  );
}

export function OrpheusWorkflowNode({ data, selected }: NodeProps<OrpheusNode>) {
  const active = data.state === "running" || data.state === "reviewing";
  const isDirector = data.kind === "director";
  const isHero = isDirector || data.kind === "critic";

  return (
    <div
      className={`relative h-full w-full bg-arena-ink px-3.5 py-3 cutout transition-transform duration-500 ease-out ${
        selected ? "focus-frame" : "border border-arena-line-dark"
      } ${active ? "z-10 scale-[1.04]" : "scale-100"}`}
    >
      {active ? (
        <span
          className={`pointer-events-none absolute -inset-1 rounded-sm border border-arena-sun/40 ${
            isDirector ? "animate-heartbeat" : "animate-pulse-ring"
          }`}
          aria-hidden
        />
      ) : null}

      <NodeHandles kind={data.kind} />

      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p
            className={`font-display leading-none text-arena-parchment ${
              isHero ? "text-xl" : "text-lg"
            }`}
          >
            {data.label}
          </p>
          {data.subtitle ? (
            <p className="mt-1.5 font-mono text-[10px] uppercase tracking-[0.16em] text-arena-sepia">
              {data.subtitle}
            </p>
          ) : null}
        </div>
        <span
          className={`mt-0.5 shrink-0 font-mono text-[10px] uppercase tracking-[0.14em] ${
            data.state === "failed"
              ? "text-arena-sun"
              : data.state === "completed"
                ? "text-heat-ok"
                : active
                  ? "text-arena-sun"
                  : "text-arena-sepia"
          }`}
        >
          {stateLabel[data.state]}
        </span>
      </div>

      <div className="mt-3.5 h-px w-full bg-arena-line-dark" />
      <div className="mt-2.5 flex items-center gap-2">
        <span
          className={`h-1.5 w-1.5 rounded-full ${
            active ? "bg-arena-sun animate-heartbeat" : "bg-arena-sepia"
          }`}
        />
        <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-arena-sepia">
          {data.kind === "agent" ? "Agent" : "Stage"}
        </span>
      </div>
    </div>
  );
}
