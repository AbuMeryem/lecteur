#version 440
// Decoupe arrondie animee (zoom accueil <-> lecteur) : la source n'est visible que dans le rectangle arrondi.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 itemSize;
    vec4 rect;
    float radius;
    float aa;          // largeur d'anticrenelage en px de l'item (1 px ecran / echelle)
};
layout(binding = 1) uniform sampler2D source;

float sdRound(vec2 p, vec2 c, vec2 b, float r) {
    vec2 q = abs(p - c) - b + vec2(r);
    return min(max(q.x, q.y), 0.0) + length(max(q, vec2(0.0))) - r;
}

void main() {
    vec2 p = qt_TexCoord0 * itemSize;
    vec2 b = rect.zw * 0.5;
    float d = sdRound(p, rect.xy + b, b, min(radius, min(b.x, b.y)));
    float cov = clamp(0.5 - d / max(aa, 0.0001), 0.0, 1.0);
    fragColor = texture(source, qt_TexCoord0) * cov * qt_Opacity;
}
