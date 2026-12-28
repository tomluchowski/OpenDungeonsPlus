#version 330 core
#extension GL_ARB_explicit_uniform_location : enable

// Added on top of a finished material: the same shine as on the gold in the walls,
// see GoldDistortion.frag

uniform sampler2D decalmap;
// Red: stars. Green: when each lights up. Blue: noise.
uniform sampler2D glintmap;
uniform float time;
in vec2 out_UV0;
in vec3 FragPos;
out vec4 color;

void main()
{
    vec3 gold = texture(decalmap, out_UV0).rgb;
    vec3 glints = texture(glintmap, 1.5 * out_UV0).rgb;
    float across = dot(FragPos, vec3(0.37, 0.61, 0.23));
    float wave = fract(0.30 * time + glints.g + across);
    float star = glints.r * max(1.0 - 6.0 * abs(wave - 0.17), 0.0);
    float shine = max(sin(1.6 * time + 5.0 * glints.b + 2.5 * across), 0.0);
    shine *= shine * shine;

    // The alpha only matters while the pile is drawn half transparent
    vec3 light = 0.45 * shine * gold + 1.3 * star;
    color = vec4(light, max(light.r, light.g));
}
