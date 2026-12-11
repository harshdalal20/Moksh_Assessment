import React, { useEffect, useRef, useState } from 'react';
import { API_BASE_URL } from '../services/api';
import type { StepResult } from 'occt-import-js';

export const StepViewer: React.FC<{ drawingId: string }> = ({ drawingId }) => {
  const host = useRef<HTMLDivElement>(null);
  const reset = useRef<() => void>(() => {});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [parts, setParts] = useState<string[]>([]);
  const selectPart = useRef<(index: number) => void>(() => {});

  useEffect(() => {
    const container = host.current;
    if (!container) return;
    let disposed = false;
    let cleanup = () => {};
    let worker: Worker | undefined;
    const abort = new AbortController();
    setLoading(true);
    setError(null);
    setParts([]);

    const load = async () => {
      const [THREE, { OrbitControls }] = await Promise.all([
        import('three'), import('three/addons/controls/OrbitControls.js'),
      ]);
      const response = await fetch(`${API_BASE_URL}/drawings/${encodeURIComponent(drawingId)}/original`, { signal: abort.signal });
      if (!response.ok) throw new Error('The original STEP file could not be loaded.');
      const bytes = new Uint8Array(await response.arrayBuffer());
      if (disposed) return;
      worker = new Worker(new URL('../services/step.worker.ts', import.meta.url), { type: 'module' });
      const model = await new Promise<StepResult>((resolve, reject) => {
        worker!.onmessage = (event: MessageEvent<{ model?: StepResult; error?: string }>) => {
          worker?.terminate();
          if (event.data.model) resolve(event.data.model);
          else reject(new Error(event.data.error || 'STEP geometry could not be read.'));
        };
        worker!.onerror = () => { worker?.terminate(); reject(new Error('The 3D model loader could not start.')); };
        worker!.postMessage(bytes, [bytes.buffer]);
      });
      if (disposed) return;
      if (!model.success || !model.meshes.length) throw new Error('This STEP file has no supported solid or surface geometry to display.');

      const scene = new THREE.Scene();
      scene.background = new THREE.Color(0xf8fafc);
      const camera = new THREE.PerspectiveCamera(45, 1, 0.01, 10000);
      const renderer = new THREE.WebGLRenderer({ antialias: true });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
      renderer.domElement.setAttribute('aria-label', 'Interactive 3D STEP model');
      container.appendChild(renderer.domElement);
      const controls = new OrbitControls(camera, renderer.domElement);
      const group = new THREE.Group();
      scene.add(group);
      scene.add(new THREE.HemisphereLight(0xffffff, 0x64748b, 2.5));
      const light = new THREE.DirectionalLight(0xffffff, 3);
      light.position.set(2, 3, 4);
      camera.add(light);
      scene.add(camera);
      const meshes: InstanceType<typeof THREE.Mesh>[] = [];
      const materials: InstanceType<typeof THREE.MeshStandardMaterial>[] = [];
      const geometries: InstanceType<typeof THREE.BufferGeometry>[] = [];
      const render = () => renderer.render(scene, camera);
      const observer = new ResizeObserver(() => resize());
      cleanup = () => {
        observer.disconnect();
        controls.removeEventListener('change', render);
        controls.dispose();
        geometries.forEach((geometry) => geometry.dispose());
        materials.forEach((material) => material.dispose());
        renderer.dispose();
        renderer.domElement.remove();
      };
      const resize = () => {
        const width = container.clientWidth || 600;
        const height = 440;
        renderer.setSize(width, height);
        camera.aspect = width / height;
        camera.updateProjectionMatrix();
        render();
      };

      model.meshes.forEach((part) => {
        const geometry = new THREE.BufferGeometry();
        geometries.push(geometry);
        geometry.setAttribute('position', new THREE.Float32BufferAttribute(part.attributes.position.array, 3));
        geometry.setIndex(part.index.array);
        if (part.attributes.normal) geometry.setAttribute('normal', new THREE.Float32BufferAttribute(part.attributes.normal.array, 3));
        else geometry.computeVertexNormals();
        const material = new THREE.MeshStandardMaterial({
          color: part.color ? new THREE.Color(...part.color) : new THREE.Color(0x6478b5),
          metalness: 0.15, roughness: 0.55, side: THREE.DoubleSide,
        });
        materials.push(material);
        const mesh = new THREE.Mesh(geometry, material);
        meshes.push(mesh);
        group.add(mesh);
      });
      const bounds = new THREE.Box3().setFromObject(group);
      const center = bounds.getCenter(new THREE.Vector3());
      const radius = Math.max(bounds.getSize(new THREE.Vector3()).length() / 2, 0.001);
      const fit = () => {
        const distance = radius / Math.sin(THREE.MathUtils.degToRad(camera.fov / 2)) * Math.max(1, 1 / camera.aspect) * 1.1;
        camera.near = Math.max(radius / 1000, 0.000001);
        camera.far = Math.max(radius * 1000, distance * 10);
        camera.position.copy(center).add(new THREE.Vector3(1, -1, 0.8).normalize().multiplyScalar(distance));
        camera.up.set(0, 0, 1);
        controls.target.copy(center);
        camera.updateProjectionMatrix();
        controls.update();
        render();
      };
      reset.current = fit;
      selectPart.current = (selected) => {
        meshes.forEach((mesh, index) => { mesh.visible = selected < 0 || selected === index; });
        render();
      };
      controls.addEventListener('change', render);
      observer.observe(container);
      resize();
      fit();
      setParts(model.meshes.map((part, index) => part.name || `Component ${index + 1}`));
      setLoading(false);
    };
    void load().catch((reason: unknown) => {
      if (!disposed) {
        cleanup();
        cleanup = () => {};
        setError(reason instanceof Error ? reason.message : 'Unable to display this STEP model.');
        setLoading(false);
      }
    });
    return () => { disposed = true; abort.abort(); worker?.terminate(); cleanup(); reset.current = () => {}; selectPart.current = () => {}; };
  }, [drawingId]);

  return <section aria-label="STEP 3D viewer" className="overflow-hidden rounded-lg border border-slate-200 bg-white">
    <div className="flex flex-wrap items-center gap-3 border-b p-3 text-xs">
      <strong>3D Model</strong>
      <button type="button" onClick={() => reset.current()} className="rounded border px-2 py-1">Fit / Reset</button>
      {parts.length > 0 && <select aria-label="Visible 3D component" defaultValue="-1" onChange={(event) => selectPart.current(Number(event.target.value))}>
        <option value="-1">All components ({parts.length})</option>
        {parts.map((part, index) => <option key={index} value={index}>{part}</option>)}
      </select>}
      <span>Drag to rotate · Right-drag to pan · Scroll to zoom</span>
    </div>
    {loading && <p role="status" className="p-3 text-sm text-slate-600">Loading 3D model…</p>}
    {error && <p role="alert" className="p-3 text-sm text-red-700">{error}</p>}
    <div ref={host} className="w-full" />
  </section>;
};
