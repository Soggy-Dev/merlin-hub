"use client";

import { useEffect, useMemo } from "react";
import * as THREE from "three";

/**
 * A shader material that keeps the uniforms object it is given. The <shaderMaterial> element copies uniforms,
 * so values changed every frame would never reach the GPU.
 */
export default function Shader({ uniforms, vertexShader, fragmentShader, ...rest }: THREE.ShaderMaterialParameters) {
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const material = useMemo(() => {
    const m = new THREE.ShaderMaterial({ vertexShader, fragmentShader, ...rest });
    if (uniforms) m.uniforms = uniforms;
    return m;
  }, [vertexShader, fragmentShader, uniforms]);
  useEffect(() => () => material.dispose(), [material]);
  return <primitive object={material} attach="material" />;
}
