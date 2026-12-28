#version 330 core
#extension GL_ARB_explicit_uniform_location : enable

// A ring that spreads from a creature in the water, and the water that lights up around it

uniform sampler2D ringMap;
uniform sampler2D waveMap;
uniform float time;
// The alpha is the age, from 0 to 1
in vec4 tint;
in vec2 out_UV0;
in vec2 mapPos;
out vec4 color;

void main()
{
    float age = tint.a;
    vec2 centred = out_UV0 - 0.5;

    vec4 ring = texture(ringMap, centred * mix(4.0, 1.25, age) + 0.5);
    float alpha = 0.40 * (1.0 - age) * ring.a;

    // The light swells quickly, next to the creature, and dies down slowly. It is brightest along the crests of the waves.
    float glow = max(1.0 - 4.0 * dot(centred, centred), 0.0);
    float left = 1.0 - age;
    glow *= glow * 9.5 * age * left * left * left;
    float web = texture(waveMap, 0.34 * mapPos + vec2(-0.027, 0.019) * time).b;
    vec3 light = glow * (vec3(0.020, 0.085, 0.110) + vec3(0.07, 0.24, 0.27) * web * web);

    color = vec4(ring.rgb * vec3(0.45, 0.65, 0.75) * alpha + light, alpha);
}
