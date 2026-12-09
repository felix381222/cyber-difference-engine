#version 300 es
precision mediump float;
in vec2 vTexCoord;
uniform sampler2D uTexture;
uniform float uTime;
uniform float uStrength;
uniform float uChromaShift;
uniform float uGrain;
uniform vec2 uResolution;
out vec4 fragColor;
void main() {
    vec2 uv = clamp(vTexCoord, 0.0, 1.0);
    vec2 offset = vec2(clamp(uChromaShift, 0.0, 0.1), 0.0);
    vec4 base = texture(uTexture, uv);
    vec3 shifted = vec3(texture(uTexture, clamp(uv + offset, 0.0, 1.0)).r,
                        base.g,
                        texture(uTexture, clamp(uv - offset, 0.0, 1.0)).b);
    vec2 pixel = floor(uv * max(uResolution, vec2(1.0)));
    float scan = 0.92 + 0.08 * cos(pixel.y * 3.14159265);
    float dotMask = smoothstep(0.0, 0.7, length(fract(pixel / 3.0) - 0.5));
    float tSeed = fract(uTime * 0.61803399) * 100.0;
    float grain = fract(sin(mod(dot(pixel + vec2(tSeed, tSeed * 1.37), vec2(12.9898, 78.233)), 6.2831853)) * 43758.5453) - 0.5;
    vec3 treated = shifted * scan * (0.96 + 0.04 * dotMask) + grain * clamp(uGrain, 0.0, 1.0) * 0.10;
    fragColor = vec4(clamp(mix(base.rgb, treated, clamp(uStrength, 0.0, 1.0)), 0.0, 1.0), base.a);
}
