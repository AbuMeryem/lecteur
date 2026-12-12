"""Genere assets/shaders/houle.frag : la houle d'ALMYS (FondHoule.tsx, CFG valide), recoloree aux couleurs du logo,
version sombre seule. Memes 7 houles, meme champ, meme lumiere que la maquette accueil2 (fond 4)."""
import math, sys

CFG = dict(scale=1.3, k=1.85, eps=0.16, relief=0.95, shine=24, specD=0.22, warp=0.6,
           amps=[1.0, 0.6, 0.4, 0.22, 0.12, 0.06, 0.04], kmul=[1.0, 1.7, 2.6, 3.9, 5.4, 7.4, 9.6], spd=[1, 2, 1, 2, 3, 2, 3])
ANG = [1.62, 1.15, 1.98, 0.92, 2.35, 1.42, 1.78]
PH = [0.0, 2.6, 4.4, 1.2, 5.3, 3.1, 0.7]
SGN = [1, -1, 1, -1, 1, -1, 1]
F = lambda n: f"{n:.4f}"
somme = sum(CFG["amps"])
houles = "\n    ".join(
    f"h += {F(a)} * sin(dot(q, vec2({F(math.cos(ANG[i]))}, {F(math.sin(ANG[i]))})) * {F(CFG['k'] * CFG['kmul'][i])} "
    f"{'+' if SGN[i] > 0 else '-'} t * {F(CFG['spd'][i])} + {F(PH[i])});"
    for i, a in enumerate(CFG["amps"]))

src = f"""#version 440
// Fond de l'accueil : la houle d'ALMYS (components/espace/FondHoule.tsx), 7 houles superposees,
// recoloree aux couleurs du logo (laque noire, reflets blanc argent bleute). Genere par tools/gen_houle.py.
// t = phase en radians (0..2pi = une revolution, 80 s, pilotee par HomeView).
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {{
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 res;
    float t;
}};

const vec3 NUIT0 = vec3(0.030, 0.031, 0.036);
const vec3 NUIT1 = vec3(0.078, 0.081, 0.094);
const vec3 AZ0 = vec3(0.30, 0.34, 0.42);
const vec3 AZ1 = vec3(0.60, 0.66, 0.78);
const vec3 AZ2 = vec3(0.86, 0.90, 1.00);

float field(vec2 p, float t) {{
    vec2 q = p;
    q += {F(CFG['warp'] * 0.55)} * vec2(sin(p.y * 1.35 + t + 2.4), sin(p.x * 1.10 - t + 0.8));
    q += {F(CFG['warp'] * 0.30)} * vec2(sin(q.y * 2.70 - 2.0 * t + 5.1), sin(q.x * 2.30 + t + 1.9));
    float h = 0.0;
    {houles}
    return h * {F(1 / somme)};
}}

void main() {{
    vec2 uv = vec2(qt_TexCoord0.x, 1.0 - qt_TexCoord0.y);
    float asp = res.x / res.y;
    vec2 p = (uv - 0.5) * vec2(asp, 1.0) * {F(CFG['scale'])};
    float e = {F(CFG['eps'])};
    float h = field(p, t), hx = field(p + vec2(e, 0.0), t), hy = field(p + vec2(0.0, e), t);
    vec3 n = normalize(vec3((h - hx) / e * {F(CFG['relief'])}, (h - hy) / e * {F(CFG['relief'])}, 1.0));
    vec3 L = normalize(vec3(-0.42, 0.58, 0.66));
    float dif = clamp(dot(n, L) * 0.5 + 0.5, 0.0, 1.0);
    float sd = clamp(dot(n, normalize(L + vec3(0.0, 0.0, 1.0))), 0.0, 1.0);
    float spec = pow(sd, {F(CFG['shine'])}), fine = pow(sd, {F(CFG['shine'] * 5)}) * 0.5;
    float amb = 0.72 + 0.28 * sin(dot(p, vec2(0.33, 0.52)) + t + h * 0.7);
    float compo = 0.58 + 0.42 * smoothstep(-0.75, 0.85, dot(uv - 0.5, vec2(0.85, 0.55)) + 0.18 * sin(t + 1.7));
    float glow = amb * compo;
    float vd = smoothstep(1.45, 0.42, length((uv - 0.5) * vec2(asp, 1.0)));
    vec3 cd = mix(NUIT0, NUIT1, clamp(uv.y * 0.55 + (h * 0.5 + 0.5) * 0.60 - 0.08, 0.0, 1.0));
    cd = mix(cd, NUIT0 * 0.72, smoothstep(0.48, 0.04, dif) * 0.55);
    cd = mix(cd, AZ0, smoothstep(0.44, 0.96, dif) * 0.18 * glow);
    cd = mix(cd, AZ1, smoothstep(0.78, 1.00, dif) * 0.07 * glow);
    cd += AZ2 * (spec * {F(CFG['specD'])} + fine * {F(CFG['specD'] * 0.5)}) * glow;
    cd *= mix(0.58, 0.87, vd);
    float dn = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
    fragColor = vec4(cd + (dn - 0.5) * (3.0 / 255.0), 1.0) * qt_Opacity;
}}
"""
open(sys.argv[1], "w", encoding="utf-8", newline="\n").write(src)
print("ok")
