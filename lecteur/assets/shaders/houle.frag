#version 440
// Fond de l'accueil : la houle d'ALMYS (components/espace/FondHoule.tsx), 7 houles superposees,
// recoloree aux couleurs du logo (laque noire, reflets blanc argent bleute). Genere par tools/gen_houle.py.
// t = phase en radians (0..2pi = une revolution, 80 s, pilotee par HomeView).
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 res;
    float t;
};

const vec3 NUIT0 = vec3(0.030, 0.031, 0.036);
const vec3 NUIT1 = vec3(0.078, 0.081, 0.094);
const vec3 AZ0 = vec3(0.30, 0.34, 0.42);
const vec3 AZ1 = vec3(0.60, 0.66, 0.78);
const vec3 AZ2 = vec3(0.86, 0.90, 1.00);

float field(vec2 p, float t) {
    vec2 q = p;
    q += 0.3300 * vec2(sin(p.y * 1.35 + t + 2.4), sin(p.x * 1.10 - t + 0.8));
    q += 0.1800 * vec2(sin(q.y * 2.70 - 2.0 * t + 5.1), sin(q.x * 2.30 + t + 1.9));
    float h = 0.0;
    h += 1.0000 * sin(dot(q, vec2(-0.0492, 0.9988)) * 1.8500 + t * 1.0000 + 0.0000);
    h += 0.6000 * sin(dot(q, vec2(0.4085, 0.9128)) * 3.1450 - t * 2.0000 + 2.6000);
    h += 0.4000 * sin(dot(q, vec2(-0.3979, 0.9174)) * 4.8100 + t * 1.0000 + 4.4000);
    h += 0.2200 * sin(dot(q, vec2(0.6058, 0.7956)) * 7.2150 - t * 2.0000 + 1.2000);
    h += 0.1200 * sin(dot(q, vec2(-0.7027, 0.7115)) * 9.9900 + t * 3.0000 + 5.3000);
    h += 0.0600 * sin(dot(q, vec2(0.1502, 0.9887)) * 13.6900 - t * 2.0000 + 3.1000);
    h += 0.0400 * sin(dot(q, vec2(-0.2077, 0.9782)) * 17.7600 + t * 3.0000 + 0.7000);
    return h * 0.4098;
}

void main() {
    vec2 uv = vec2(qt_TexCoord0.x, 1.0 - qt_TexCoord0.y);
    float asp = res.x / res.y;
    vec2 p = (uv - 0.5) * vec2(asp, 1.0) * 1.3000;
    float e = 0.1600;
    float h = field(p, t), hx = field(p + vec2(e, 0.0), t), hy = field(p + vec2(0.0, e), t);
    vec3 n = normalize(vec3((h - hx) / e * 0.9500, (h - hy) / e * 0.9500, 1.0));
    vec3 L = normalize(vec3(-0.42, 0.58, 0.66));
    float dif = clamp(dot(n, L) * 0.5 + 0.5, 0.0, 1.0);
    float sd = clamp(dot(n, normalize(L + vec3(0.0, 0.0, 1.0))), 0.0, 1.0);
    float spec = pow(sd, 24.0000), fine = pow(sd, 120.0000) * 0.5;
    float amb = 0.72 + 0.28 * sin(dot(p, vec2(0.33, 0.52)) + t + h * 0.7);
    float compo = 0.58 + 0.42 * smoothstep(-0.75, 0.85, dot(uv - 0.5, vec2(0.85, 0.55)) + 0.18 * sin(t + 1.7));
    float glow = amb * compo;
    float vd = smoothstep(1.45, 0.42, length((uv - 0.5) * vec2(asp, 1.0)));
    vec3 cd = mix(NUIT0, NUIT1, clamp(uv.y * 0.55 + (h * 0.5 + 0.5) * 0.60 - 0.08, 0.0, 1.0));
    cd = mix(cd, NUIT0 * 0.72, smoothstep(0.48, 0.04, dif) * 0.55);
    cd = mix(cd, AZ0, smoothstep(0.44, 0.96, dif) * 0.18 * glow);
    cd = mix(cd, AZ1, smoothstep(0.78, 1.00, dif) * 0.07 * glow);
    cd += AZ2 * (spec * 0.2200 + fine * 0.1100) * glow;
    cd *= mix(0.58, 0.87, vd);
    float dn = fract(sin(dot(gl_FragCoord.xy, vec2(12.9898, 78.233))) * 43758.5453);
    fragColor = vec4(cd + (dn - 0.5) * (3.0 / 255.0), 1.0) * qt_Opacity;
}
