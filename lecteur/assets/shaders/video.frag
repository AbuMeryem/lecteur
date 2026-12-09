#version 440
// Image video affichee plus petite que sa source (4K sur ecran 1080p) : reduction par noyau de Lanczos (a = 2)
// elargi au facteur de reduction, au lieu de l'echantillonnage bilineaire du GPU (equivalent a une moyenne 2x2
// a 50 %, plus floue que la reference ffmpeg lanczos : mesure dans _captures\qualite).
// Le noyau est SEPARABLE (poids = wx * wy) : deux passes de 1 x N prises (horizontale vers un calque
// largeur ecran x hauteur source, puis verticale) au lieu d'une passe de N x N. Resultat identique au
// noyau 2D normalise (sum wx wy c / sum wx wy), 8 fois moins de lectures en 4K -> 1080p (mpv fait de meme :
// « separated scaling » pour les filtres non EWA). Mesure : la passe 2D unique saturait le GPU Intel
// (_captures\fps).
// Video HDR (PQ/HLG) : la table 3D de lecteur_app/hdr.py est appliquee APRES la reduction, sur des valeurs en
// flottant (calques RGBA16F), sans quantification 8 bits intermediaire.
// Video 10 bits (P010) : correction des decalages 8 bits que Qt applique a ce format (Player.yuvFix).
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 srcSize;     // texels de la source (calque lu par cette passe)
    vec2 dstSize;     // pixels produits par cette passe
    float useLut;     // 1 : video PQ/HLG
    vec4 yuvFix;      // P010 : rgb * x + (y, z, w) (decalages 8 bits de Qt corriges) ; x = 0 : rien
    vec2 axis;        // (1, 0) passe horizontale, (0, 1) passe verticale, (0, 0) pas de reduction
    float finalPass;  // 1 : derniere passe (couleurs : P010, table 3D, opacite) ; 0 : passe intermediaire
};
layout(binding = 1) uniform sampler2D source;
layout(binding = 2) uniform sampler2D lut;

const float N = 64.0;
const float T = 8.0;
const float PI = 3.14159265;

vec3 slice(vec2 rg, float b) {
    vec2 tile = vec2(mod(b, T), floor(b / T));
    vec2 uv = (tile * N + 0.5 + rg * (N - 1.0)) / (T * N);
    return texture(lut, uv).rgb;
}

vec3 applyLut(vec3 rgb) {
    rgb = clamp(rgb, 0.0, 1.0);
    float b = rgb.b * (N - 1.0);
    float b0 = floor(b);
    float b1 = min(b0 + 1.0, N - 1.0);
    return mix(slice(rgb.rg, b0), slice(rgb.rg, b1), b - b0);
}

void main() {
    vec4 c;
    // facteur de reduction sur l'axe de la passe ; noyau borne a 2,5x (10 prises), au-dela le calque est deja reduit
    float sz = dot(srcSize, axis);
    float f = clamp(sz / max(dot(dstSize, axis), 1.0), 1.0, 2.5);
    if (sz < 0.5) {                                                 // pas de reduction : lecture directe
        c = texture(source, qt_TexCoord0);
    } else {
        vec2 t = qt_TexCoord0 * srcSize;
        float p = dot(t, axis) - 0.5;                               // centre du pixel, en texels, sur l'axe
        ivec2 other = ivec2(floor(t)) * ivec2(axis.yx);             // texel fixe sur l'autre axe
        ivec2 ax = ivec2(axis);
        float r = ceil(2.0 * f);                                    // rayon du noyau elargi
        float i0 = floor(p - r + 1.0);
        int maxc = int(sz) - 1;
        ivec2 maxo = ivec2(srcSize) - 1;
        other = clamp(other, ivec2(0), maxo * ivec2(axis.yx));
        vec4 acc = vec4(0.0);
        float wsum = 0.0;
        // poids lanczos2(t) = 2 sin(pi t) sin(pi t / 2) / (pi t)^2 = s^2 c / th^2 avec th = pi t / 2, s = sin th,
        // c = cos th. D'une prise a la suivante th avance d'un pas fixe d = pi / (2 f) : sinus et cosinus par
        // recurrence (2 fonctions trigonometriques par pixel au lieu de 2 par prise ; ecart < 1e-6).
        float d = PI / (2.0 * f);
        float s = sin((i0 - p) * d), co = cos((i0 - p) * d);
        float sd = sin(d), cd = cos(d);
        for (int i = 0; i < 10; ++i) {
            float x = i0 + float(i);
            if (x > p + r) break;
            float th = (x - p) * d;
            float w = abs(th) < 1.5708e-4 ? 1.0 : (abs(th) >= PI ? 0.0 : s * s * co / (th * th));
            float s1 = s * cd + co * sd;
            co = co * cd - s * sd;
            s = s1;
            if (w == 0.0) continue;
            int q = clamp(int(x), 0, maxc);
            acc += texelFetch(source, other + ax * q, 0) * w;
            wsum += w;
        }
        c = acc / max(wsum, 1e-5);
    }
    if (finalPass < 0.5) {
        fragColor = c;                                              // intermediaire : premultiplie, non borne
        return;
    }
    vec3 rgb = c.a > 0.0 ? max(c.rgb / c.a, vec3(0.0)) : vec3(0.0);
    if (yuvFix.x > 0.0) rgb = max(rgb * yuvFix.x + yuvFix.yzw, vec3(0.0));
    if (useLut > 0.5) rgb = applyLut(rgb);
    else rgb = clamp(rgb, 0.0, 1.0);
    float a = clamp(c.a, 0.0, 1.0);
    fragColor = vec4(rgb * a, a) * qt_Opacity;
}
