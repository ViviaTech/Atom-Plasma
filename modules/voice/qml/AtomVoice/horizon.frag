// Neutrino's light on the bar (Horizon.qml): a thin line lying on the window's bottom edge (the islands' top
// line), brightest at the centre and fading out along it (a gaussian, `spread` = its half-length), with a soft
// glow around it, over a soft dark shade that keeps it readable on bright wallpapers (invisible on dark ones).
// Colour: primary -> tertiary across the screen, like the islands' hairline; the core a little whiter.
// Premultiplied output.
// Build (both files are committed; Qt loads the .qsb):
//   /usr/lib/qt6/bin/qsb --glsl "100 es,120,150" --hlsl 50 --msl 12 -o horizon.frag.qsb horizon.frag
#version 440
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 boxSize;           // window logical px
    float spread;           // px: the line's half-length
    float level;            // 0..1: how bright
    float core;             // px: the line's half-thickness
    float glow;             // px: how far the glow reaches
    float shade;            // 0..1: the dark band under the light
    vec4 colA;              // the left end's colour
    vec4 colB;              // the right end's
};

void main() {
    vec2 p = qt_TexCoord0 * boxSize;
    float dx = (p.x - 0.5 * boxSize.x) / max(spread, 0.5);
    float along = exp(-2.0 * dx * dx);              // 1 at the centre, ~0.14 at +-spread
    float d = boxSize.y - core - p.y;               // px above the line's centre (one core above the edge)
    float line = exp(-(d * d) / max(core * core, 0.01));
    float halo = exp(-abs(d) / max(glow, 0.5)) * 0.3;
    float a = clamp((line + halo) * along * level, 0.0, 1.0);
    float sw = 3.0 * core;
    float s = clamp(exp(-(d * d) / (sw * sw)) * along * shade * min(level, 1.0), 0.0, 1.0);
    vec3 c = mix(colA.rgb, colB.rgb, qt_TexCoord0.x);
    c = mix(c, vec3(1.0), 0.45 * line * along);     // a hotter core
    fragColor = vec4(c * a, a + s * (1.0 - a)) * qt_Opacity;     // the light over its shade
}
