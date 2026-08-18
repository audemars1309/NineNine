"use client";

import { Html, Line, OrbitControls } from "@react-three/drei";
import { Canvas } from "@react-three/fiber";

export interface CQPoint {
  label: string;
  cost: number;
  grounding: number | null;
  latency: number;
  color: string;
}

const S = 6; // cube size

function norm(v: number, max: number): number {
  return max > 0 ? (v / max) * S : 0;
}

function Scene({ points }: { points: CQPoint[] }) {
  const maxCost = Math.max(...points.map((p) => p.cost), 1e-9);
  const maxLat = Math.max(...points.map((p) => p.latency), 1);

  return (
    <>
      <ambientLight intensity={0.7} />
      <pointLight position={[6, 8, 6]} intensity={1.1} />
      {/* Axes */}
      <Line points={[[0, 0, 0], [S, 0, 0]]} color="#f87171" lineWidth={1.5} />
      <Line points={[[0, 0, 0], [0, S, 0]]} color="#34d399" lineWidth={1.5} />
      <Line points={[[0, 0, 0], [0, 0, S]]} color="#22d3ee" lineWidth={1.5} />
      <Html position={[S + 0.4, 0, 0]} center distanceFactor={12}>
        <div style={{ color: "#f87171", fontSize: 11, whiteSpace: "nowrap" }}>Cost →</div>
      </Html>
      <Html position={[0, S + 0.4, 0]} center distanceFactor={12}>
        <div style={{ color: "#34d399", fontSize: 11, whiteSpace: "nowrap" }}>Grounding ↑</div>
      </Html>
      <Html position={[0, 0, S + 0.4]} center distanceFactor={12}>
        <div style={{ color: "#22d3ee", fontSize: 11, whiteSpace: "nowrap" }}>Latency ⊙</div>
      </Html>

      {points.map((p, i) => {
        const pos: [number, number, number] = [
          norm(p.cost, maxCost),
          (p.grounding ?? 0) * S,
          norm(p.latency, maxLat),
        ];
        return (
          <group key={i} position={pos}>
            <mesh>
              <sphereGeometry args={[0.28, 20, 20]} />
              <meshStandardMaterial color={p.color} emissive={p.color} emissiveIntensity={0.6} />
            </mesh>
            <Html position={[0, 0.5, 0]} center distanceFactor={12} pointerEvents="none">
              <div style={{ color: "#e7e9ee", fontSize: 11, whiteSpace: "nowrap" }}>{p.label}</div>
            </Html>
          </group>
        );
      })}
      <OrbitControls enablePan={false} minDistance={6} maxDistance={30} />
    </>
  );
}

export default function CostQualityCanvas({ points }: { points: CQPoint[] }) {
  return (
    <Canvas camera={{ position: [10, 8, 12], fov: 50 }} dpr={[1, 1.75]}>
      <group position={[-S / 2, -S / 2, -S / 2]}>
        <Scene points={points} />
      </group>
    </Canvas>
  );
}
