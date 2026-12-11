declare module 'occt-import-js' {
  export interface StepMesh {
    name: string;
    color?: [number, number, number];
    attributes: { position: { array: number[] }; normal?: { array: number[] } };
    index: { array: number[] };
  }
  export interface StepResult {
    success: boolean;
    meshes: StepMesh[];
    root: { name: string; meshes: number[]; children: StepResult['root'][] };
  }
  export default function init(options: { locateFile: (path: string) => string }): Promise<{
    ReadStepFile: (bytes: Uint8Array, options: null) => StepResult;
  }>;
}
