"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  BackgroundVariant,
  ReactFlowProvider,
  useNodesState,
  useEdgesState,
  useReactFlow,
  addEdge,
  type Connection,
  type Edge,
  MarkerType,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";

import {
  OrpheusWorkflowNode,
  type OrpheusNode,
} from "@/components/dashboard/nodes/OrpheusWorkflowNode";
import { NodeInspector } from "@/components/dashboard/NodeInspector";
import { ActivityCue } from "@/components/dashboard/ActivityCue";
import { nodeInspectors } from "@/lib/mock/dashboard";
import { useSessionProduction } from "@/lib/mock/use-session-production";
import {
  baseNodeLayout,
  buildActivityCue,
  inspectorForNode,
  nodeStatesFromProduction,
} from "@/lib/mock/canvas-from-production";

const nodeTypes = { orpheus: OrpheusWorkflowNode };

const NODE_W = 188;
const NODE_H = 100;

/** Bump when genome nodes/edges change so React Flow remounts (HMR-safe). */
const GENOME_TOPOLOGY = "v3-node-size";

/** Always keep neighbors in frame so punch-in never empties the canvas. */
const NEIGHBORS: Record<string, string[]> = {
  story: ["screenplay"],
  screenplay: ["story", "planning"],
  planning: ["screenplay", "visual", "audio", "casting"],
  visual: ["planning", "audio", "director"],
  audio: ["planning", "visual", "casting", "director"],
  casting: ["planning", "audio", "localization", "director"],
  localization: ["casting", "director"],
  director: ["visual", "audio", "casting", "critic", "assembly"],
  critic: ["director", "correction"],
  correction: ["critic", "visual"],
  assembly: ["director", "export", "correction"],
  export: ["assembly"],
};

function expandFocus(ids: string[]): string[] {
  const out = new Set(ids);
  for (const id of ids) {
    for (const n of NEIGHBORS[id] ?? []) out.add(n);
  }
  // Never frame fewer than a readable cluster
  if (out.size < 3) {
    out.add("planning");
    out.add("director");
    out.add("visual");
  }
  return [...out];
}

function buildEdges(activeIds: Set<string>): Edge[] {
  type EdgeSpec = {
    source: string;
    target: string;
    sourceHandle?: string;
    targetHandle?: string;
  };

  const pairs: EdgeSpec[] = [
    { source: "story", target: "screenplay", sourceHandle: "out", targetHandle: "in" },
    {
      source: "screenplay",
      target: "planning",
      sourceHandle: "out",
      targetHandle: "in",
    },
    {
      source: "planning",
      target: "visual",
      sourceHandle: "to-visual",
      targetHandle: "in",
    },
    {
      source: "planning",
      target: "audio",
      sourceHandle: "to-audio",
      targetHandle: "in",
    },
    {
      source: "planning",
      target: "casting",
      sourceHandle: "to-casting",
      targetHandle: "in",
    },
    {
      source: "planning",
      target: "localization",
      sourceHandle: "to-locale",
      targetHandle: "in",
    },
    {
      source: "visual",
      target: "director",
      sourceHandle: "out",
      targetHandle: "from-visual",
    },
    {
      source: "audio",
      target: "director",
      sourceHandle: "out",
      targetHandle: "from-audio",
    },
    {
      source: "casting",
      target: "director",
      sourceHandle: "out",
      targetHandle: "from-casting",
    },
    {
      source: "localization",
      target: "director",
      sourceHandle: "out",
      targetHandle: "from-locale",
    },
    {
      source: "director",
      target: "critic",
      sourceHandle: "to-critic",
      targetHandle: "in",
    },
    {
      source: "critic",
      target: "correction",
      sourceHandle: "to-correction",
      targetHandle: "in",
    },
    {
      source: "director",
      target: "assembly",
      sourceHandle: "to-assembly",
      targetHandle: "in",
    },
    {
      source: "correction",
      target: "visual",
      sourceHandle: "out",
      targetHandle: "from-correction",
    },
    {
      source: "assembly",
      target: "export",
      sourceHandle: "out",
      targetHandle: "in",
    },
  ];

  return pairs.map(({ source, target, sourceHandle, targetHandle }) => {
    const active = activeIds.has(source) || activeIds.has(target);
    return {
      id: `${source}-${target}`,
      source,
      target,
      sourceHandle,
      targetHandle,
      type: "smoothstep",
      pathOptions: { offset: 24, borderRadius: 14 },
      animated: active,
      style: {
        stroke: active ? "#d4722a" : "#8a7d68",
        strokeWidth: active ? 2 : 1.35,
      },
      markerEnd: {
        type: MarkerType.ArrowClosed,
        color: active ? "#d4722a" : "#8a7d68",
        width: 14,
        height: 14,
      },
    };
  });
}

function CanvasInner({
  onNodeSelect,
}: {
  onNodeSelect?: (nodeId: string | null) => void;
}) {
  const { production } = useSessionProduction();
  const { fitView, getNodes } = useReactFlow();
  const cue = useMemo(() => buildActivityCue(production), [production]);
  const states = useMemo(
    () => nodeStatesFromProduction(production),
    [production],
  );

  const layoutNodes: OrpheusNode[] = useMemo(() => {
    return baseNodeLayout().map((n) => {
      const tall =
        n.id === "director" || n.id === "planning" || n.id === "critic";
      return {
        id: n.id,
        type: "orpheus" as const,
        position: n.position,
        style: { width: NODE_W, height: tall ? 120 : NODE_H },
        data: {
          ...n.data,
          state: states[n.id],
        },
        selected: cue.focusNodeIds.includes(n.id),
      };
    });
    // GENOME_TOPOLOGY forces recompute after topology edits / Fast Refresh
  }, [states, cue.focusNodeIds, GENOME_TOPOLOGY]);

  const topologyIds = useMemo(
    () => layoutNodes.map((n) => n.id).join("|"),
    [layoutNodes],
  );

  const activeEdgeIds = useMemo(() => {
    return new Set(
      Object.entries(states)
        .filter(([, s]) => s === "running" || s === "reviewing")
        .map(([id]) => id),
    );
  }, [states]);

  const [nodes, setNodes, onNodesChange] = useNodesState(layoutNodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState(
    buildEdges(activeEdgeIds),
  );
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [followMode, setFollowMode] = useState(true);
  const cameraToken = useRef(0);
  const focusIdsRef = useRef(cue.focusNodeIds);
  focusIdsRef.current = cue.focusNodeIds;

  const focusKey = cue.focusNodeIds.join(",");
  const beatKey = `${production?.tick ?? 0}:${production?.stage ?? ""}:${focusKey}`;

  /** Safe overview — always shows the genome. */
  const showAll = useCallback(
    (animated = true) => {
      void fitView({
        padding: 0.2,
        duration: animated ? 700 : 0,
        maxZoom: 0.75,
        minZoom: 0.28,
      });
    },
    [fitView],
  );

  /**
   * Gentle pan toward the live operation without tunnel-zooming
   * so hard that blocks leave the viewport.
   */
  const followFocus = useCallback(
    (ids: string[], animated = true) => {
      const present = getNodes();
      if (!present.length) {
        showAll(animated);
        return;
      }

      const cluster = expandFocus(ids.length ? ids : ["director"]);
      const known = cluster.filter((id) => present.some((n) => n.id === id));
      if (!known.length) {
        showAll(animated);
        return;
      }

      void fitView({
        nodes: known.map((id) => ({ id })),
        padding: 0.45,
        duration: animated ? 850 : 0,
        maxZoom: 0.95,
        minZoom: 0.35,
      });
    },
    [fitView, getNodes, showAll],
  );

  useEffect(() => {
    setNodes(layoutNodes);
    setEdges(buildEdges(activeEdgeIds));
  }, [layoutNodes, topologyIds, activeEdgeIds, setNodes, setEdges]);

  // After nodes sync, keep them framed
  useEffect(() => {
    if (!followMode) return;
    const token = ++cameraToken.current;
    const t = window.setTimeout(() => {
      if (cameraToken.current !== token) return;
      followFocus(focusIdsRef.current, true);
    }, 220);
    return () => {
      window.clearTimeout(t);
    };
  }, [beatKey, followMode, followFocus]);

  useEffect(() => {
    if (cue.kind === "user") {
      setSelectedId("director");
    } else if (cue.focusNodeIds[0]) {
      setSelectedId(cue.focusNodeIds[0]);
    }
  }, [cue.kind, focusKey, production?.tick, cue.focusNodeIds]);

  const inspector = useMemo(() => {
    if (!selectedId) return null;
    return inspectorForNode(
      selectedId,
      production,
      nodeInspectors[selectedId] ?? null,
    );
  }, [selectedId, production]);

  const onConnect = (connection: Connection) => {
    setEdges((eds) =>
      addEdge(
        {
          ...connection,
          animated: true,
          style: { stroke: "#d4722a", strokeWidth: 2 },
          markerEnd: {
            type: MarkerType.ArrowClosed,
            color: "#d4722a",
            width: 16,
            height: 16,
          },
        },
        eds,
      ),
    );
  };

  return (
    <div className="relative h-full min-h-[280px] w-full bg-arena-ink">
      <div className="pointer-events-none absolute left-3 top-3 z-10">
        <p className="font-mono text-[8px] uppercase tracking-[0.2em] text-arena-sun">
          Production genome
        </p>
        <h2 className="font-display text-lg text-arena-parchment/90 md:text-xl">
          Workflow canvas
        </h2>
      </div>

      <ActivityCue cue={cue} />

      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnect}
        nodeTypes={nodeTypes}
        minZoom={0.2}
        maxZoom={1.4}
        defaultViewport={{ x: 24, y: 40, zoom: 0.55 }}
        proOptions={{ hideAttribution: true }}
        onInit={() => {
          // Always land on full genome first — never start zoomed into void
          window.setTimeout(() => {
            showAll(false);
            if (followMode) {
              window.setTimeout(() => {
                followFocus(focusIdsRef.current, true);
              }, 400);
            }
          }, 60);
        }}
        onNodeClick={(_, node) => {
          setFollowMode(false);
          setSelectedId(node.id);
          onNodeSelect?.(node.id);
          void fitView({
            nodes: expandFocus([node.id]).map((id) => ({ id })),
            padding: 0.4,
            duration: 600,
            maxZoom: 1.05,
          });
        }}
        onPaneClick={() => {
          setSelectedId(null);
          onNodeSelect?.(null);
        }}
        onMoveStart={(event) => {
          if (event == null) return;
          const type = "type" in event ? String(event.type) : "";
          if (
            type === "mousedown" ||
            type === "touchstart" ||
            type === "wheel" ||
            type === "pointerdown"
          ) {
            setFollowMode(false);
            cameraToken.current += 1;
          }
        }}
        className="bg-arena-ink"
      >
        <Background
          variant={BackgroundVariant.Lines}
          gap={28}
          color="#2a2a2a"
          lineWidth={0.5}
        />
        <Controls showInteractive={false} />
        <MiniMap
          pannable
          zoomable
          maskColor="rgba(10,10,10,0.75)"
          nodeColor={(n) => {
            const state = (n.data as OrpheusNode["data"] | undefined)?.state;
            if (state === "running" || state === "reviewing") return "#d4722a";
            if (state === "completed") return "#e8d9a8";
            return "#2a2a2a";
          }}
        />
      </ReactFlow>

      <div className="absolute bottom-3 right-3 z-20 flex gap-2">
        <button
          type="button"
          onClick={() => {
            setFollowMode(false);
            cameraToken.current += 1;
            showAll(true);
          }}
          className="border border-arena-line-dark bg-arena-charcoal/90 px-3 py-2 font-mono text-[9px] uppercase tracking-[0.16em] text-arena-sepia hover:border-arena-sun hover:text-arena-sun"
        >
          Show all
        </button>
        <button
          type="button"
          onClick={() => {
            setFollowMode(true);
            followFocus(cue.focusNodeIds, true);
          }}
          className={`border bg-arena-charcoal/90 px-3 py-2 font-mono text-[9px] uppercase tracking-[0.16em] ${
            followMode
              ? "border-arena-sun text-arena-sun"
              : "border-arena-sun/60 text-arena-sun hover:border-arena-sun"
          }`}
        >
          {followMode ? "Following…" : "Follow activity"}
        </button>
      </div>

      {inspector && selectedId !== "critic" ? (
        <NodeInspector
          payload={inspector}
          onClose={() => {
            setSelectedId(null);
            onNodeSelect?.(null);
          }}
        />
      ) : null}
    </div>
  );
}

export function WorkflowCanvas({
  onNodeSelect,
}: {
  onNodeSelect?: (nodeId: string | null) => void;
} = {}) {
  return (
    <ReactFlowProvider key={GENOME_TOPOLOGY}>
      <CanvasInner onNodeSelect={onNodeSelect} />
    </ReactFlowProvider>
  );
}
