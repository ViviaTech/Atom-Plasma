// Aurora glass for taskbar islands and popup sheets (LiquidBar.qml, Glass.qml, the Theme page's previews):
// a silky translucent mesh of the palette's three accents (primary / secondary / tertiary) over the
// frosted wallpaper, with a soft glass rim. (Liquid glass is its own material: LiquidGlass.qml.)
//
// Build (both files are committed; Qt loads the .qsb):
//   /usr/lib/qt6/bin/qsb --glsl "100 es,120,150" --hlsl 50 --msl 12 -o aurora_glass.frag.qsb aurora_glass.frag
#version 440
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 boxSize;           // element logical px
    vec2 rectPos;           // element top-left in screen logical px (for wallpaper alignment)
    vec2 screenSize;        // screen logical px
    float bevel;            // rim band width (logical px)
    float dpr;              // device pixel ratio
    vec4 radii;             // corner radii (topLeft, topRight, bottomRight, bottomLeft) logical px
    vec4 tintColor;         // glass body tint (RGB)
    vec4 rimA;              // primary accent (RGB)
    vec4 rimB;              // tertiary accent (RGB)
    vec4 rimC;              // secondary accent (RGB)
    float glassAlpha;       // overall opacity of the body (KWin's live blur shows through the rest)
    float isLight;          // 1.0 light theme, 0.0 dark theme
    float isJewel;          // 1.0 for the launcher's jewel island
    float flatBottom;       // 1.0 for screen-bottom notch islands (no rim along the screen's edges)
};

layout(binding = 2) uniform sampler2D blurTex;

float sdRoundBox4(vec2 p, vec2 b, vec4 r) {
    float cr = (p.y < 0.0) ? ((p.x < 0.0) ? r.x : r.y)
                           : ((p.x < 0.0) ? r.w : r.z);
    cr = min(cr, min(b.x, b.y));
    vec2 q = abs(p) - b + vec2(cr);
    return min(max(q.x, q.y), 0.0) + length(max(q, 0.0)) - cr;
}

vec3 liftVibrancy(vec3 c, float sat) {
    float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
    return clamp(mix(vec3(l), c, sat), 0.0, 1.0);
}

vec2 reflectUv(vec2 u) {
    vec2 m = mod(abs(u), 2.0);
    return clamp(1.0 - abs(1.0 - m), vec2(0.002), vec2(0.998));
}

void main() {
    vec2 p = qt_TexCoord0 * boxSize;
    vec2 halfB = boxSize * 0.5;
    vec2 lp = p - halfB;
    float aa = 0.75 / max(dpr, 1.0);

    float d = sdRoundBox4(lp, halfB, radii);
    float mask = 1.0 - smoothstep(-aa, aa, d);
    if (mask < 0.002) { fragColor = vec4(0.0); return; }

    // A notch's rim stops at the screen's edges: its rim follows a box carried on past them.
    float extB = flatBottom > 0.5 ? bevel * 2.0 : 0.0;
    float extL = (flatBottom > 0.5 && radii.x < 0.5) ? bevel * 2.0 : 0.0;
    float extR = (flatBottom > 0.5 && radii.y < 0.5) ? bevel * 2.0 : 0.0;
    vec2 bevelB = vec2(halfB.x + (extL + extR) * 0.5, halfB.y + extB);
    vec2 bevelP = vec2(lp.x - (extR - extL) * 0.5, lp.y - extB);
    vec4 bevelR = flatBottom > 0.5 ? vec4(radii.x, radii.y, 0.0, 0.0) : radii;
    float dBevel = sdRoundBox4(bevelP, bevelB, bevelR);

    vec2 baseUv = (rectPos + p) / max(screenSize, vec2(1.0));
    vec3 accentGrad = mix(rimA.rgb, rimB.rgb, qt_TexCoord0.x);
    float rimStroke = smoothstep(-2.0, -0.4, dBevel) * (1.0 - smoothstep(-0.4, 0.7, dBevel));
    float topWeight = clamp(0.85 - qt_TexCoord0.y * 0.55, 0.2, 1.0);

    vec2 uv = qt_TexCoord0;
    vec2 wuv = vec2(uv.x - 0.5, uv.y - 0.5);
    float g1 = exp(-dot(wuv - vec2(-0.34, -0.18), wuv - vec2(-0.34, -0.18)) * 5.2);
    float g2 = exp(-dot(wuv - vec2(0.04, 0.22), wuv - vec2(0.04, 0.22)) * 5.8);
    float g3 = exp(-dot(wuv - vec2(0.36, -0.12), wuv - vec2(0.36, -0.12)) * 5.2);
    vec3 baseFrost = liftVibrancy(texture(blurTex, reflectUv(baseUv)).rgb, 1.15);
    vec3 silk = mix(tintColor.rgb, baseFrost, isLight > 0.5 ? 0.22 : 0.16);
    float sK = isLight > 0.5 ? 0.38 : 0.48;
    silk = mix(silk, liftVibrancy(rimA.rgb, 1.35), clamp(g1 * sK, 0.0, 0.62));
    silk = mix(silk, liftVibrancy(rimC.rgb, 1.35), clamp(g2 * sK * 0.88, 0.0, 0.56));
    silk = mix(silk, liftVibrancy(rimB.rgb, 1.35), clamp(g3 * sK, 0.0, 0.62));
    if (isJewel > 0.5) {
        silk = mix(silk, accentGrad * 0.80, 0.68);
    }
    float sheen = smoothstep(0.55, 0.0, uv.y) * (isLight > 0.5 ? 0.18 : 0.09);
    vec3 col = silk + vec3(1.0) * sheen;
    col += mix(vec3(1.0), accentGrad, 0.45) * (rimStroke * topWeight * (isLight > 0.5 ? 0.65 : 0.52));
    float outA = clamp(glassAlpha + rimStroke * 0.35, 0.0, 1.0) * mask * qt_Opacity;
    fragColor = vec4(clamp(col, 0.0, 1.0) * outA, outA);
}
