#version 440
// Reflet de verre sur une vignette survolee (focus tvOS) : halo blanc bleute centre sur le pointeur,
// decoupe aux angles arrondis de la vignette. Valide sur la maquette accueil2 le 12/12/2026.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 itemSize;
    vec2 center;        // pointeur, en pixels de la vignette
    float radius;       // angles
    float reach;        // rayon du halo (px)
    float strength;     // 0..1
    float dpr;
};

float sdRound(vec2 p, vec2 c, vec2 b, float r) {
    vec2 q = abs(p - c) - b + vec2(r);
    return min(max(q.x, q.y), 0.0) + length(max(q, vec2(0.0))) - r;
}

void main() {
    vec2 p = qt_TexCoord0 * itemSize;
    float px = 1.0 / max(dpr, 1.0);
    float cov = clamp(0.5 - sdRound(p, itemSize * 0.5, itemSize * 0.5, radius) / px, 0.0, 1.0);
    float d = length(p - center) / reach;
    // radial-gradient(circle, .10 au centre, .03 a 45 %, 0 au bord) de la maquette
    float a = d < 0.45 ? mix(0.10, 0.03, d / 0.45) : mix(0.03, 0.0, clamp((d - 0.45) / 0.55, 0.0, 1.0));
    a *= strength * cov;
    fragColor = vec4(vec3(0.925, 0.949, 1.0) * a, a) * qt_Opacity;
}
