// Atom's Liquid Glass: one surface of it (LiquidGlass.qml sets every input and documents them).
//
// The optics are those of Liquid Glass UI's engine (github.com/bilalgursen/liquid-glass, engine.ts,
// MIT: notice below), kept to what one surface needs: no droplets, blobs or melting neighbours.
// Lengths are in design units (u): the look is designed on a glass 120 u tall, so it reads the same
// at every size (LiquidGlass.unit = rest height / 120 logical px).
//   - the body: a rounded box, one radius per corner; a bevel whose height field lights it
//   - lens (controls): what lies behind bends inwards near the rim, its colours split a little,
//     softer towards the rim; radial (panels): a steep pull towards the centre right at the rim,
//     under a gaussian frost; tinted: the glass's own colour, thinning towards the rim
//   - a tint over it, a darker top reflection, inner shading inside the rim, a rim light and a
//     fresnel glow, a rim that mirrors the colours around the glass, a warm caustic at the bottom
//   - an optional line just inside the rim and an outline on the edge, and a soft drop shadow
//     (drawn only where the item reaches past the body)
// Colours come out premultiplied, like everything Qt Quick blends.
//
// Build (both files are committed; Qt loads the .qsb):
//   /usr/lib/qt6/bin/qsb --glsl "300 es,150,330" --hlsl 50 --msl 12 -o liquid_glass.frag.qsb liquid_glass.frag
//
// The optics: Copyright (c) 2026 Bilal Abdullah Gürşen, MIT License. Permission is hereby granted,
// free of charge, to any person obtaining a copy of this software and associated documentation files
// (the "Software"), to deal in the Software without restriction, including without limitation the
// rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the
// Software, and to permit persons to whom the Software is furnished to do so, subject to the
// following conditions: The above copyright notice and this permission notice shall be included in
// all copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT
// WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
// MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
// AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN
// ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR
// THE USE OR OTHER DEALINGS IN THE SOFTWARE.
#version 440
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    // Where things are
    vec2 itemSize;          // this item (logical px)
    vec2 itemPos;           // its top-left on the screen (logical px): where the backdrop is read
    float unit;             // logical px per u
    float dpr;              // device px per logical px
    vec2 center;            // the body's centre, from the item's top-left (u)
    vec2 halfSize;          // the body's half size (u)
    vec4 corners;           // corner radii: top left, top right, bottom right, bottom left (u)
    vec4 fieldCorners;      // the radii the lens's bend follows: at least as round as `band` (u)
    float bevel;            // width of the lit bevel (u)
    float band;             // width of the band that bends, when it must not follow the corners (u; 0 = it does)
    // What shows through
    float bendMode;         // 0 = lens, 1 = radial, 2 = tinted (no backdrop: the tint's colour)
    float refraction;       // lens: the pull at the rim (u)
    float magnify;          // lens: magnification of the middle (0 = none)
    float dispersion;       // how far apart the colours are read along the bend
    float blurCenter;       // lens: blur in the middle, in mip levels at the reference density
    float blurEdge;         // ... and at the rim
    vec2 radial;            // radial: the pull at the rim, per axis (u)
    float bendCurve;        // falloff of the bend from the rim inwards (an exponent)
    float edgeBand;         // how far in the bend reaches (x bevel; radial: x the shorter half / 0.35)
    float frostBlur;        // frost: gaussian deviation (u; 0 = sharp)
    float frostEdge;        // x the frost at the rim
    float frostMix;         // how much of the frost shows over the sharp bend
    float saturation;       // vibrancy of what shows through
    vec4 tint;              // tint colour (rgb) and how much of it covers the glass (a)
    float edgeClear;        // tinted: how much the rim thins towards the page colour
    vec4 surface;           // the page under it all (rgb): where the pictures are empty
    // Light
    float rim;              // rim light
    float rimWidth;         // x its line's width
    float fresnel;          // fresnel glow on the lit side
    float inner;            // inner shading
    float topReflection;    // the darker top reflection
    float topBase;          // ... its floor
    float caustic;          // warm light gathering inside the bottom edge
    vec2 lightDir;          // where the rim light leans to (a unit vector, y down)
    float lightMix;         // how much it leans (0 = the studio light alone)
    // The rim mirrors what surrounds the glass
    vec4 mirror;            // on the rim's line, in the band inside it, that band's depth (u), how much a darker neighbour dims
    vec4 seen;              // shares of the look's near, middle and far part, the gain
    vec2 bounce;            // the rim light's far side: its brightness, how much it takes the surroundings' colour
    float mirrorFall;       // how fast the picture fades from the rim inwards (an exponent)
    float mirrorSoft;       // the patch each point gathers (u)
    float mirrorReach;      // how far the rim's edge looks (u)
    vec2 underCount;        // from what difference the picture under the glass counts, and counts in full
    // Lines
    vec4 line;              // a line just inside the rim: rgb, alpha
    float lineSize;         // its width (u; 0 = none)
    vec4 outline;           // a line on the very edge: rgb, alpha
    float outlineSize;      // its width (u; 0 = none)
    // Drop shadow
    float shadowAmount;
    float shadowSoft;       // (u)
    float shadowOffset;     // (u, downwards)
    float shadowFlush;      // 1 = whole from the edge on
    // The pictures and where each lies on the screen (logical px)
    vec4 backRect;          // what lies behind the glass (mipmapped)
    vec4 aroundRect;        // what surrounds it, for the mirror (mipmapped; may be the same picture)
};
layout(binding = 1) uniform sampler2D backTex;
layout(binding = 2) uniform sampler2D aroundTex;

const vec3 LUMA = vec3(0.2126, 0.7152, 0.0722);

// A point of the item (u) -> the backdrop picture's uv.
vec2 toUv(vec2 d) {
    vec2 s = itemPos + d * unit;
    return clamp((s - backRect.xy) / backRect.zw, vec2(0.0005), vec2(0.9995));
}
// The backdrop at lod levels of blur, counted in device px (the picture may be coarser or finer).
vec3 backdrop(vec2 st, float lod) {
    float bias = log2(float(textureSize(backTex, 0).x) / max(backRect.z * dpr, 1.0));
    vec4 c = textureLod(backTex, st, max(lod + bias, 0.0));
    return c.rgb + (1.0 - c.a) * surface.rgb;
}
// What surrounds the glass, at a point of the item (u), blurred over spread (u).
vec3 around(vec2 d, float spread) {
    vec2 s = itemPos + d * unit;
    vec2 st = clamp((s - aroundRect.xy) / aroundRect.zw, vec2(0.002), vec2(0.998));
    float texels = unit * float(textureSize(aroundTex, 0).x) / max(aroundRect.z, 1.0);
    vec4 c = textureLod(aroundTex, st, log2(max(spread * texels, 1.0)));
    return c.rgb + (1.0 - c.a) * surface.rgb;
}
// Frosted glass: the backdrop under a gaussian of deviation sigma (u), 32 taps on a golden-angle
// spiral out to 2.5 deviations, each from a mip about as wide as the gap between taps.
vec3 frosted(vec2 p, float sigma) {
    float lod = max(log2(sigma * 0.8 * unit * dpr) - 0.5, 0.0);
    vec3 sum = vec3(0.0);
    float total = 0.0;
    for (int i = 0; i < 32; i++) {
        float f = float(i) + 0.5;
        float r = sqrt(f / 32.0) * 2.5 * sigma;
        float a = f * 2.39996323;
        float w = exp(-0.5 * r * r / (sigma * sigma));
        sum += backdrop(toUv(p + r * vec2(cos(a), sin(a))), lod) * w;
        total += w;
    }
    return sum / total;
}
// The sharp bend: the backdrop at p pushed by bend, its colours split slightly.
vec3 bent(vec2 p, vec2 bend, float split, float lod) {
    return vec3(
        backdrop(toUv(p + bend * (1.0 + split)), lod).r,
        backdrop(toUv(p + bend), lod).g,
        backdrop(toUv(p + bend * (1.0 - split)), lod).b);
}
float roundRect(vec2 p, vec2 b, float r) {
    vec2 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}
// The body, with a radius of its own in each corner.
float bodyRect(vec2 p, vec4 r) {
    return roundRect(p, halfSize, p.x < 0.0 ? (p.y < 0.0 ? r.x : r.w) : (p.y < 0.0 ? r.y : r.z));
}
float shape(vec2 p) { return bodyRect(p, corners); }
// The body with corners at least as round as the bend is deep.
float field(vec2 p) { return bodyRect(p, fieldCorners); }
// Darkening is worked out on linear colour; on sRGB values the same factor is k^(1/2.2).
float dim(float k) { return pow(clamp(k, 0.0, 1.0), 1.0 / 2.2); }
vec3 dim(vec3 k) { return pow(clamp(k, 0.0, 1.0), vec3(1.0 / 2.2)); }
float height(vec2 p) {
    float t = pow(clamp(-shape(p) / bevel, 0.0, 1.0), 1.0 / 1.4);
    return sqrt(1.0 - (1.0 - t) * (1.0 - t));
}
// Radial bend: towards the centre, strongest at the rim.
float radialRatio(float d) {
    return clamp(1.0 - abs(d) / (min(halfSize.x, halfSize.y) * edgeBand / 0.35), 0.0, 1.0);
}
vec2 radialBend(vec2 q, float d) {
    float k = pow(radialRatio(d), bendCurve) * smoothstep(1.5 / unit, -0.5 / unit, d);
    return -q / max(length(q), 1e-4) * k * radial;
}
// Frost after the radial bend: every tap bent on its own; taps outside the glass are left out.
vec3 frostedRadial(vec2 q, float dq, float sigma) {
    float lod = max(log2(sigma * 0.8 * unit * dpr) - 0.5, 0.0);
    vec3 sum = vec3(0.0);
    float total = 0.0;
    for (int i = 0; i < 32; i++) {
        float f = float(i) + 0.5;
        float r = sqrt(f / 32.0) * 2.5 * sigma;
        float a = f * 2.39996323;
        vec2 t = q + r * vec2(cos(a), sin(a));
        float dt = shape(t);
        float w = exp(-0.5 * r * r / (sigma * sigma)) * step(dt, 0.0);
        sum += backdrop(toUv(center + t + radialBend(t, dt)), lod) * w;
        total += w;
    }
    return total > 1e-4 ? sum / total : backdrop(toUv(center + q + radialBend(q, dq)), lod);
}

void main() {
    vec2 px = qt_TexCoord0 * itemSize;
    vec2 local = px / unit - center;
    float dist = shape(local);
    float ny = local.y / halfSize.y;
    float nx = local.x / halfSize.x;
    float ly = local.y;
    float devicePx = 1.0 / (unit * dpr);

    // Drop shadow: tight + ambient, kept near the glass, faded before the item's edge.
    vec4 outsideCol = vec4(0.0);
    if (shadowAmount > 0.0) {
        float vFade = smoothstep(-0.1, 0.9, ny) * 0.92 + 0.08;
        float outside = mix(smoothstep(-4.0, 14.0, dist), 1.0, shadowFlush);
        float near = 1.0 - smoothstep(-6.0, shadowSoft, shape(local - vec2(0.0, shadowOffset)));
        float far = 1.0 - smoothstep(-10.0, shadowSoft * 1.5, shape(local - vec2(0.0, shadowOffset * 1.6)));
        vec2 dev = px * dpr;
        vec2 devSize = itemSize * dpr;
        float border = min(min(dev.x, dev.y), min(devSize.x - dev.x, devSize.y - dev.y));
        float sh = clamp((near + far) * shadowAmount * vFade * outside, 0.0, 0.85) * smoothstep(0.0, 14.0, border);
        outsideCol = vec4(0.0, 0.0, 0.0, 1.0 - dim(1.0 - sh));
    }

    float aa = max(fwidth(dist), 1e-4);
    float mask = 1.0 - smoothstep(-aa, aa, dist);
    if (mask <= 0.0) {
        fragColor = outsideCol * qt_Opacity;
        return;
    }

    // Surface normal from the bevel's height field.
    float e = 1.25;
    float h = height(local);
    vec2 grad = vec2(height(local + vec2(e, 0.0)) - h, height(local + vec2(0.0, e)) - h) / e;
    vec3 normal = normalize(vec3(-grad * 42.0, 1.0));
    float depth = clamp(1.0 - h, 0.0, 1.0);
    float edge = 1.0 - smoothstep(0.0, bevel * edgeBand, -dist);
    vec2 dir = normalize(vec2(shape(local + vec2(e, 0.0)) - dist, shape(local + vec2(0.0, e)) - dist) + 1e-6);
    // Blur follows screen density (the reference: 2.27 device px per u).
    float blurShift = log2(max(unit * dpr / 2.27, 1e-3));

    vec3 glass;
    if (bendMode > 1.5) {
        // Tinted glass: its own colour in the middle, thinning towards the rim.
        glass = mix(surface.rgb, tint.rgb, 1.0 - edge * edgeClear);
    } else if (bendMode > 0.5) {
        // Radial: a pull towards the centre right at the rim, then the frost.
        float ratio = radialRatio(dist);
        float sharpLod = max(blurShift, 0.0);
        if (frostBlur > 0.0 && dist < 1.0) {
            vec3 frost = frostedRadial(local, dist, frostBlur * mix(1.0, frostEdge, pow(ratio, 1.3)));
            glass = frostMix < 1.0 ? mix(bent(center + local, radialBend(local, dist), dispersion * 0.35, sharpLod), frost, frostMix) : frost;
        } else {
            glass = bent(center + local, radialBend(local, dist), dispersion * 0.35, sharpLod);
        }
    } else {
        // Lens: the middle as it is (or magnified), bent inwards at the rim. Square corners bend
        // as deep as a pill would, following rounder corners so the bend has no diagonal seams.
        float bendEdge = edge;
        vec2 bendDir = dir;
        if (band > 0.0) {
            float fd = field(local);
            bendDir = normalize(vec2(field(local + vec2(e, 0.0)) - fd, field(local + vec2(0.0, e)) - fd) + 1e-6);
            bendEdge = 1.0 - smoothstep(0.0, band, -fd);
        }
        vec2 magnified = local / (magnify * h + 1.0);
        vec2 bend = -bendDir * refraction * pow(bendEdge, bendCurve);
        float split = dispersion * 0.35;
        float lod = max(mix(blurCenter, blurEdge, pow(bendEdge, 1.3)) + blurShift, 0.0);
        vec2 at = center + magnified;
        if (frostBlur > 0.0 && dist < 1.0) {
            vec3 frost = frosted(at + bend, frostBlur * mix(1.0, frostEdge, pow(bendEdge, 1.3)));
            glass = frostMix < 1.0 ? mix(bent(at, bend, split, lod), frost, frostMix) : frost;
        } else {
            glass = bent(at, bend, split, lod);
        }
    }
    if (saturation != 1.0 && bendMode < 1.5) glass = max(mix(vec3(dot(glass, LUMA)), glass, saturation), 0.0);

    // Top reflection: the upper half a little darker, a touch less in blue.
    float top = (1.0 - smoothstep(-0.05, 0.75, ny)) * (1.0 - nx * 0.12) * topReflection * 0.6 + topBase;
    glass *= dim(1.0 - vec3(1.0, 1.0, 0.72) * top);
    // The tint (clear glass: tinted glass is its colour already).
    if (bendMode < 1.5) glass = mix(glass, tint.rgb, tint.a);

    // Inner shading: just inside the rim, a wide band on the left, a deep ring.
    float up = clamp(-dir.y, 0.0, 1.0);
    float right = clamp(dir.x, 0.0, 1.0);
    float left = clamp(-dir.x, 0.0, 1.0);
    float down = clamp(dir.y, 0.0, 1.0);
    float innerBand = smoothstep(bevel * -0.19, bevel * -0.024, dist);
    glass *= dim(1.0 - innerBand * (up + left * 0.6 + right * 0.3 + down * 0.15) * inner * 2.2);
    float deepBand = smoothstep(bevel * -0.73, bevel * -0.13, dist);
    glass *= dim(1.0 - deepBand * left * inner * 2.0);
    float hx = (dist + bevel * 0.45) / (bevel * 0.26);
    float ring = exp(-hx * hx);
    glass *= dim(1.0 - ring * (right * 0.9 + up * 0.5 + left * 0.4 + down * 0.3) * inner * 1.5);

    // Rim light + fresnel: a studio light on the ends, leaning towards lightDir by lightMix.
    float fres = pow(clamp(1.0 - normal.z, 0.0, 1.0), 6.0);
    float rimW = max(devicePx * 1.1, 1.0) * rimWidth;
    float rimLine = 1.0 - smoothstep(0.0, rimW * 1.6, abs(dist + rimW * 1.8));
    float fall = exp(-(ly / 30.0) * (ly / 30.0));
    float studio = right * right * fall * 0.9 + down * down * 0.2 + left * left * 0.55;
    float lightCos = dot(dir, lightDir);
    float facing = clamp(lightCos, 0.0, 1.0);
    float away = clamp(-lightCos, 0.0, 1.0);
    float aimed = facing * facing * 0.9 + away * away * 0.55;
    float lean = lightMix * 0.4;
    float rimDir = mix(studio, aimed, lean);
    float front = mix(right, facing, lean);
    float back = mix(left, away, lean);

    // What this point of the rim mirrors. The bevel is a curved mirror: its very edge looks far
    // out, the way the rim faces, and the look shortens with depth to nothing at the band's inner
    // end, so a neighbour's colour is squeezed into the rim facing it. What the glass lies on is
    // gathered the same way on the inner side: the mirror shows only what differs from that.
    float into = clamp(-dist / mirror.z, 0.0, 1.0);
    float look = mirrorReach * (1.0 - into);
    vec2 rimAt = center + local - dir * dist;
    vec2 across = vec2(-dir.y, dir.x) * mirrorSoft * 0.7;
    bool mirrors = mirror.x + mirror.y > 0.0 && into < 1.0;
    float inside = min(halfSize.x, halfSize.y);
    vec3 seenCol = vec3(0.0);
    vec3 under = mirrors ? vec3(0.0) : surface.rgb;
    // (What is seen also colours the rim light's far side: glass with neither mirror nor light reads none of it.)
    if (mirrors || rim > 0.0) {
        for (int i = 0; i < 3; i++) {
            float w = i == 0 ? seen.x : (i == 1 ? seen.y : seen.z);
            float ahead = look * (0.4 + 0.3 * float(i));
            vec2 at = rimAt + dir * ahead;
            seenCol += (around(at, mirrorSoft) * 0.4 + around(at + across, mirrorSoft) * 0.3 + around(at - across, mirrorSoft) * 0.3) * w;
            if (mirrors) {
                vec2 below = rimAt - dir * min(ahead, inside);
                under += (around(below, mirrorSoft) * 0.4 + around(below + across, mirrorSoft) * 0.3 + around(below - across, mirrorSoft) * 0.3) * w;
            }
        }
    }
    vec3 lies = abs(under - surface.rgb);
    under = mix(surface.rgb, under, smoothstep(underCount.x, underCount.y, max(max(lies.r, lies.g), lies.b)));
    // The light is white where it lands; its far side and the bottom are lit by what bounces back
    // from the surroundings, and take their colour.
    float seenMax = max(max(seenCol.r, seenCol.g), seenCol.b);
    vec3 bounced = mix(vec3(1.0), seenCol / max(seenMax, 1e-3), smoothstep(0.08, 0.5, seenMax) * bounce.y);
    vec3 rimCol = mix(vec3(1.0), bounced, down * 0.6);
    rimCol = mix(rimCol, bounced * bounce.x, back * 0.85);
    glass += rimCol * (rimLine * rimDir * rim + fres * front * fresnel * step(0.001, rim));

    // The mirror: a neighbour of another colour shows on the rim that faces it; a darker one dims it.
    vec3 differs = (seenCol - under) * seen.w;
    float much = max(max(abs(differs.r), abs(differs.g)), abs(differs.b));
    vec3 hue = differs / max(much, 1e-4);
    much = min(much, 1.0);
    float bandK = pow(1.0 - into, mirrorFall) * mirror.y * smoothstep(0.0, rimW * 1.8, -dist);
    float mirrored = min(max(rimLine * mirror.x, bandK), 1.0) * much;
    glass *= 1.0 - max(-hue, 0.0) * mirrored * mirror.w;
    glass += max(clamp(under + hue, 0.0, 1.0) - glass, 0.0) * mirrored;

    // Caustic: warm light gathering inside the bottom edge.
    glass += vec3(1.0, 0.92, 0.86) * smoothstep(0.72, 0.98, depth) * down * caustic;

    // A line just inside the edge, and an outline on the very edge over it.
    float lineAlpha = step(1e-4, lineSize) * line.a;
    glass = mix(glass, line.rgb, smoothstep(-lineSize - aa, -lineSize + aa, dist) * lineAlpha);
    if (outlineSize > 0.0) glass = mix(glass, outline.rgb, smoothstep(-outlineSize - aa, -outlineSize + aa, dist) * outline.a);

    vec4 col = mix(outsideCol, vec4(clamp(glass, 0.0, 1.0), 1.0), mask);
    fragColor = col * qt_Opacity;
}
