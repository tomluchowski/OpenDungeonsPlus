#version 330 core
#extension GL_ARB_explicit_uniform_location : enable

// Water: waves that bend what is seen through them and catch the light. The waves come from a
// texture (see scripts/textures/generate_effects.py), so that it stays cheap on weak graphics cards.

uniform sampler2D waterMap;
// Red and green: slope of the waves. Blue: web of light that they throw on the bottom.
uniform sampler2D waveMap;
uniform float time;
uniform vec4 diffuseSurface;

in vec2 mapPos;
in vec3 toCamera;
in vec3 lighting;
in vec3 lightDir;
out vec4 color;

void main()
{
    // Two layers of waves that cross each other never look like a sliding picture
    vec3 wavesA = texture(waveMap, 0.21 * mapPos + vec2(0.021, 0.013) * time).rgb;
    vec3 wavesB = texture(waveMap, 0.34 * mapPos + vec2(-0.027, 0.019) * time).rgb;
    vec2 slope = wavesA.rg + wavesB.rg - 1.0;

    vec3 body = texture(waterMap, 0.45 * mapPos + 0.16 * slope + vec2(0.010, 0.016) * time).rgb;
    float web = wavesA.b * wavesB.b;
    body = 0.26 * body + vec3(0.000, 0.012, 0.018) + vec3(0.03, 0.11, 0.13) * web;

    vec3 normal = normalize(vec3(-0.8 * slope, 1.0));
    vec3 view = normalize(toCamera);
    float strength = length(lightDir);
    vec3 halfway = normalize(lightDir / max(strength, 0.001) + view);
    float glint = max(dot(normal, halfway), 0.0);
    glint *= glint; glint *= glint; glint *= glint;
    glint *= glint; glint *= glint;

    // Seen at a low angle, water shows less of its bottom and more of the vault above
    float grazing = 1.0 - max(dot(normal, view), 0.0);
    grazing *= grazing;
    vec3 col = mix(body, vec3(0.10, 0.15, 0.20), 0.6 * grazing) * lighting * (1.0 + 0.35 * (slope.x + slope.y));
    glint *= min(strength, 1.0);
    col += 0.35 * glint * vec3(0.85, 0.95, 1.0);

    // Tiles out of sight are given a dark diffuse colour
    col *= mix(0.35, 1.0, diffuseSurface.r);
    color = vec4(col, min(0.84 + 0.15 * grazing + 0.3 * glint, 1.0));
}
