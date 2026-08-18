"use client";

import { OrbitControls } from "@react-three/drei";
import { Canvas } from "@react-three/fiber";

export interface MapPoint {
  chunk_id: string;
  filename: string;
  x: number;
  y: number;
  z: number;
  retrieved: boolean;
  snippet: string;
}

const DOC_COLORS = ["#6366f1", "#22d3ee", "#a855f7", "#f59e0b", "#ec4899", "#10b981"];
const SCALE = 6;

function colorFor(filename: string): string {
  let h = 0;
  for (const ch of filename) h = (h * 31 + ch.charCodeAt(0)) & 0xffff;
  return DOC_COLORS[h % DOC_COLORS.length];
}

function Scene({
  points,
  queryPoint,
  onSelect,
}: {
  points: MapPoint[];
  queryPoint: { x: number; y: number; z: number } | null;
  onSelect: (p: MapPoint) => void;
}) {
  return (
    <>
      <ambientLight intensity={0.7} />
      <pointLight position={[6, 8, 6]} intensity={1.1} />
      {points.map((p) => (
        <mesh
          key={p.chunk_id}
          position={[p.x * SCALE, p.y * SCALE, p.z * SCALE]}
          onClick={(e) => {
            e.stopPropagation();
            onSelect(p);
          }}
          onPointerOver={(e) => {
            e.stopPropagation();
            document.body.style.cursor = "pointer";
          }}
          onPointerOut={() => (document.body.style.cursor = "auto")}
        >
          <sphereGeometry args={[p.retrieved ? 0.28 : 0.16, 16, 16]} />
          <meshStandardMaterial
            color={p.retrieved ? "#34d399" : colorFor(p.filename)}
            emissive={p.retrieved ? "#34d399" : "#000000"}
            emissiveIntensity={p.retrieved ? 0.8 : 0}
            opacity={p.retrieved ? 1 : 0.75}
            transparent
          />
        </mesh>
      ))}
      {queryPoint && (
        <mesh position={[queryPoint.x * SCALE, queryPoint.y * SCALE, queryPoint.z * SCALE]}>
          <octahedronGeometry args={[0.4, 0]} />
          <meshStandardMaterial color="#22d3ee" emissive="#22d3ee" emissiveIntensity={1.2} wireframe />
        </mesh>
      )}
      <OrbitControls enablePan={false} minDistance={4} maxDistance={30} />
    </>
  );
}

export default function KnowledgeMapCanvas({
  points,
  queryPoint,
  onSelect,
}: {
  points: MapPoint[];
  queryPoint: { x: number; y: number; z: number } | null;
  onSelect: (p: MapPoint) => void;
}) {
  return (
    <Canvas camera={{ position: [0, 3, 12], fov: 55 }} dpr={[1, 1.75]}>
      <Scene points={points} queryPoint={queryPoint} onSelect={onSelect} />
    </Canvas>
  );
}
