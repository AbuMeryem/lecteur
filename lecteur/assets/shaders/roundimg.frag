#version 440
// Image a angles arrondis nets (recadrage « cover »), avec deux anneaux de 1 px a l'exterieur :
// un clair (ring1) puis un sombre (ring2), comme les box-shadow de la maquette.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 itemSize;
    float margin;       // marge autour de l'image pour les anneaux
    float radius;
    vec4 crop;          // zone de la texture affichee (u, v, du, dv)
    vec4 fill;          // couleur de fond si pas d'image
    float hasImage;
    float ring1A;
    float ring2A;
    float dpr;
};
layout(binding = 1) uniform sampler2D source;

float sdRound(vec2 p, vec2 c, vec2 b, float r) {
    vec2 q = abs(p - c) - b + vec2(r);
    return min(max(q.x, q.y), 0.0) + length(max(q, vec2(0.0))) - r;
}

void main() {
    vec2 p = qt_TexCoord0 * itemSize;
    vec2 b = itemSize * 0.5 - vec2(margin);
    vec2 c = itemSize * 0.5;
    float px = 1.0 / max(dpr, 1.0);
    float d = sdRound(p, c, b, radius);
    float cov = clamp(0.5 - d / px, 0.0, 1.0);
    vec2 local = (p - vec2(margin)) / (2.0 * b);
    vec4 img = hasImage > 0.5 ? texture(source, crop.xy + local * crop.zw) : vec4(fill.rgb * fill.a, fill.a);
    vec4 inside = img * cov;
    float r1 = clamp(0.5 + d / px, 0.0, 1.0) * clamp(0.5 - (d - 1.0) / px, 0.0, 1.0) * ring1A;
    float r2 = clamp(0.5 + (d - 1.0) / px, 0.0, 1.0) * clamp(0.5 - (d - 2.0) / px, 0.0, 1.0) * ring2A;
    vec4 o = vec4(vec3(r1), r1 + r2);
    fragColor = (inside + o * (1.0 - inside.a)) * qt_Opacity;
}
