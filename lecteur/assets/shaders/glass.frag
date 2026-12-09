#version 440
// Verre « Liquid Glass » d'iOS 27, en une passe : flou de la video (texture source), voile,
// reflet 1 px en haut, liseré bas, contour interieur 1 px et bord assombri 1 px a l'exterieur.
// La forme (rectangle arrondi) est un uniforme anime : le menu « sort du bouton » sans deformation.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 itemSize;      // taille de l'item (px logiques)
    vec4 shape;         // x, y, l, h de la forme dans l'item
    float radius;
    float pad;          // marge de la texture source autour de l'item
    vec4 tint;          // voile : rgb + opacite (non premultiplie)
    vec4 under;         // couleur sous la video (zones transparentes de la source)
    vec4 solidColor;    // repli sans transparence (Windows : effets de transparence coupes)
    float solid;
    float topA;
    float botA;
    float ringA;
    float outerA;
    float dpr;
    vec2 glowCenter;    // lueur interieure au point d'appui (WWDC25 « illuminates from within »)
    float glowA;        // 0..1, seule l'opacite s'anime
};
layout(binding = 1) uniform sampler2D source;

float sdRound(vec2 p, vec2 c, vec2 b, float r) {
    vec2 q = abs(p - c) - b + vec2(r);
    return min(max(q.x, q.y), 0.0) + length(max(q, vec2(0.0))) - r;
}

void main() {
    vec2 p = qt_TexCoord0 * itemSize;
    vec2 b = shape.zw * 0.5;
    vec2 c = shape.xy + b;
    float r = min(radius, min(b.x, b.y));
    float px = 1.0 / max(dpr, 1.0);
    float d = sdRound(p, c, b, r);
    float cov = clamp(0.5 - d / px, 0.0, 1.0);

    vec3 col;
    float a;
    if (solid > 0.5) {
        col = solidColor.rgb;
        a = solidColor.a;
    } else {
        vec2 uv = (p + vec2(pad)) / (itemSize + vec2(2.0 * pad));
        vec4 s = texture(source, uv);                       // premultiplie
        vec3 bg = s.rgb + (1.0 - s.a) * under.rgb;
        col = mix(bg, tint.rgb, tint.a);
        a = 1.0;
    }
    // Normale du bord (gradient de la distance signee) : le reflet depend de l'orientation du bord,
    // comme le verre d'iOS 26/27 (WWDC25 « Meet Liquid Glass » : reflets speculaires qui suivent la forme).
    vec2 e = vec2(0.5, 0.0);
    vec2 n = normalize(vec2(sdRound(p + e.xy, c, b, r) - sdRound(p - e.xy, c, b, r),
                            sdRound(p + e.yx, c, b, r) - sdRound(p - e.yx, c, b, r)) + vec2(1e-5));
    vec2 L = normalize(vec2(-0.55, -1.0));                 // lumiere en haut, legerement a gauche
    float facing = dot(n, L);
    float spec = pow(max(facing, 0.0), 3.2);               // arc haut-gauche
    float bounce = pow(max(-facing, 0.0), 4.0);            // contre-reflet bas-droite, plus faible

    // Lueur d'appui (« illuminates from within ») : douce, a l'echelle de la capsule
    float gr = max(shape.w * 1.4, 56.0);
    float gl = glowA * smoothstep(1.0, 0.0, length(p - glowCenter) / gr);
    col = mix(col, vec3(1.0), 0.12 * gl);

    // Lisere net (1,25 px) : base tres faible + reflet oriente ; epaisseur : voile lumineux interieur qui s'eteint en 5 px
    // Lisere net : exactement 1 pixel physique, aligne sur le bord, sans halo (un halo floute le trace a 1x)
    float line = cov * clamp(0.5 + (d + px) / px, 0.0, 1.0);
    float rimI = ringA + topA * spec + botA * bounce + 0.35 * gl;
    float w = clamp(line * rimI, 0.0, 1.0);

    float ia = cov * (a * (1.0 - w) + w);
    vec3 irgb = cov * (col * a * (1.0 - w) + vec3(w));
    float outer = clamp(0.5 + d / px, 0.0, 1.0) * clamp(0.5 - (d - 1.0) / px, 0.0, 1.0) * outerA;
    float oa = outer * (1.0 - ia);
    fragColor = vec4(irgb, ia + oa) * qt_Opacity;
}
