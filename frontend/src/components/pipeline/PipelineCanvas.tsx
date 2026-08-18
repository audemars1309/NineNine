"use client";

import { Html, Line, OrbitControls } from "@react-three/drei";
import { Canvas, useFrame } from "@react-three/fiber";
import { useMemo, useRef } from "react";
import type { Mesh } from "three";

import { EDGES, NODES, NODE_BY_ID, STATE_COLOR, isEdgeActive, type NodeState } from "@/components/pipeline/graph";

function Node({
  id,
  label,
  pos,
  state,
  structural,
  onSelect,
}: {
  id: string;
  label: string;
  pos: [number, number, number];
  state: NodeState;
  structural?: boolean;
  onSelect: (id: string) => void;
}) {
  const ref = useRef<Mesh>(null);
  const color = structural ? "#6366f1" : STATE_COLOR[state] ?? STATE_COLOR.idle;
  const active = !structural && state === "processing";
  const dim = !structural && (state === "skipped" || state === "idle");

  useFrame((s) => {
    if (ref.current && active) {
      const p = 1 + Math.sin(s.clock.elapsedTime * 6) * 0.12;
      ref.current.scale.setScalar(p);
    } else if (ref.current) {
      ref.current.scale.setScalar(1);
    }
  });

  return (
    <group position={pos}>
      <mesh
        ref={ref}
        onClick={(e) => {
          e.stopPropagation();
          onSelect(id);
        }}
        onPointerOver={(e) => {
          e.stopPropagation();
          document.body.style.cursor = "pointer";
        }}
        onPointerOut={() => (document.body.style.cursor = "auto")}
      >
        <sphereGeometry args={[0.42, 24, 24]} />
        <meshStandardMaterial
          color={color}
          emissive={color}
          emissiveIntensity={dim ? 0.05 : active ? 0.9 : 0.5}
          transparent
          opacity={dim ? 0.35 : 1}
          roughness={0.35}
          metalness={0.3}
        />
      </mesh>
      <Html position={[0, -0.72, 0]} center distanceFactor={14} pointerEvents="none">
        <div
          style={{
            color: dim ? "#626a7d" : "#e7e9ee",
            fontSize: 12,
            fontWeight: 500,
            whiteSpace: "nowrap",
            fontFamily: "var(--font-geist-sans), sans-serif",
          }}
        >
          {label}
        </div>
      </Html>
    </group>
  );
}

function Flow({ from, to }: { from: [number, number, number]; to: [number, number, number] }) {
  const ref = useRef<Mesh>(null);
  // Deterministic, stable per-edge phase offset so particles are staggered.
  const offset = ((from[0] * 7.13 + to[1] * 3.71) % 1 + 1) % 1;
  useFrame((s) => {
    if (!ref.current) return;
    const t = (s.clock.elapsedTime * 0.9 + offset) % 1;
    ref.current.position.set(
      from[0] + (to[0] - from[0]) * t,
      from[1] + (to[1] - from[1]) * t,
      from[2] + (to[2] - from[2]) * t,
    );
  });
  return (
    <mesh ref={ref}>
      <sphereGeometry args={[0.09, 12, 12]} />
      <meshStandardMaterial color="#22d3ee" emissive="#22d3ee" emissiveIntensity={1.4} />
    </mesh>
  );
}

function Scene({
  nodeStates,
  running,
  reducedMotion,
  structural,
  onSelect,
}: {
  nodeStates: Record<string, NodeState>;
  running: boolean;
  reducedMotion: boolean;
  structural?: boolean;
  onSelect: (id: string) => void;
}) {
  const activeEdges = useMemo(
    () => EDGES.filter(([a, b]) => isEdgeActive(a, b, nodeStates)),
    [nodeStates],
  );

  return (
    <>
      <ambientLight intensity={0.6} />
      <pointLight position={[0, 6, 8]} intensity={1.2} />
      {EDGES.map(([a, b]) => {
        const active = structural || isEdgeActive(a, b, nodeStates);
        return (
          <Line
            key={`${a}-${b}`}
            points={[NODE_BY_ID[a].pos, NODE_BY_ID[b].pos]}
            color={structural ? "#3a3f6a" : active ? "#34d399" : "#1e2230"}
            lineWidth={active ? 2 : 1}
            transparent
            opacity={active ? 0.9 : 0.35}
          />
        );
      })}
      {running &&
        !structural &&
        !reducedMotion &&
        activeEdges.map(([a, b]) => <Flow key={`f-${a}-${b}`} from={NODE_BY_ID[a].pos} to={NODE_BY_ID[b].pos} />)}
      {NODES.map((n) => (
        <Node
          key={n.id}
          id={n.id}
          label={n.label}
          pos={n.pos}
          state={nodeStates[n.id] ?? "idle"}
          structural={structural}
          onSelect={onSelect}
        />
      ))}
      <OrbitControls
        enablePan={false}
        minDistance={9}
        maxDistance={26}
        maxPolarAngle={Math.PI / 1.7}
        minPolarAngle={Math.PI / 3}
      />
    </>
  );
}

export default function PipelineCanvas({
  nodeStates,
  running,
  structural,
  onSelect,
}: {
  nodeStates: Record<string, NodeState>;
  running: boolean;
  structural?: boolean;
  onSelect?: (id: string) => void;
}) {
  const reducedMotion =
    typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  return (
    <Canvas camera={{ position: [0, 2, 16], fov: 50 }} dpr={[1, 1.75]}>
      <Scene
        nodeStates={nodeStates}
        running={running}
        reducedMotion={reducedMotion}
        structural={structural}
        onSelect={onSelect ?? (() => {})}
      />
    </Canvas>
  );
}
