#version 440
// Video HDR (PQ/HLG) sur ecran SDR : table 3D 64^3 calculee par la gestion de couleurs de Qt (lecteur_app/hdr.py),
// rangee en 8 x 8 tranches de 64 x 64 ; interpolation trilineaire (bilineaire materielle + melange entre tranches).
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
};
layout(binding = 1) uniform sampler2D source;
layout(binding = 2) uniform sampler2D lut;

const float N = 64.0;
const float T = 8.0;

vec3 slice(vec2 rg, float b) {
    vec2 tile = vec2(mod(b, T), floor(b / T));
    vec2 uv = (tile * N + 0.5 + rg * (N - 1.0)) / (T * N);
    return texture(lut, uv).rgb;
}

void main() {
    vec4 c = texture(source, qt_TexCoord0);
    vec3 rgb = c.a > 0.0 ? clamp(c.rgb / c.a, 0.0, 1.0) : vec3(0.0);
    float b = rgb.b * (N - 1.0);
    float b0 = floor(b);
    float b1 = min(b0 + 1.0, N - 1.0);
    vec3 o = mix(slice(rgb.rg, b0), slice(rgb.rg, b1), b - b0);
    fragColor = vec4(o * c.a, c.a) * qt_Opacity;
}
