#version 330 core
#extension GL_ARB_explicit_uniform_location : enable

// Lava: plates of dark crust carried along by slow currents, with the glow of the melt in the
// cracks between them. Everything irregular comes from textures (see
// scripts/textures/generate_effects.py), so that it stays cheap on weak graphics cards.

// Red: glow of the cracks. Green: shade of the rock. Blue: how open the cracks are around there.
uniform sampler2D crustMap;
// Red and green: speed of the current. Blue: gas bubbles. Alpha: when each one bursts.
uniform sampler2D flowMap;
uniform float time2;
in vec3 FragPos;
out vec4 color;

void main()
{
    vec2 p = FragPos.xy;
    vec2 current = texture(flowMap, 0.045 * p).rg - 0.5;
    // Bending the pattern by the current as well keeps the eye from finding where it repeats
    vec2 uv = 0.19 * p + 0.35 * current.yx;
    // Some stretches run hot, others are nearly crusted over
    float river = clamp(0.5 + 1.5 * (current.x - current.y), 0.0, 1.0);

    // The crust moves with the current for a while, then starts again from its place. Two copies
    // take turns, each one hidden while it goes back, so the plates never get pulled out of shape.
    float cycle = 0.055 * time2 + 0.6 * current.x;
    float phaseA = fract(cycle);
    float phaseB = fract(cycle + 0.5);
    vec3 crustA = texture(crustMap, uv - 0.80 * current * (phaseA - 0.5)).rgb;
    vec3 crustB = texture(crustMap, uv - 0.80 * current * (phaseB - 0.5) + vec2(0.37, 0.61)).rgb;
    float turn = smoothstep(0.25, 0.75, abs(2.0 * phaseA - 1.0));
    vec3 crust = mix(crustA, crustB, turn);

    // Gas comes up through the melt: a spot that slowly heats up, and flares when it bursts
    vec2 gas = texture(flowMap, 0.13 * p + 0.05 * crust.gb).ba;
    float phase = fract(0.13 * time2 + gas.y);
    float flare = gas.x * (0.3 + crust.g) * (0.35 * phase * phase + 0.9 * max(1.0 - 9.0 * abs(phase - 0.93), 0.0));

    // The heat breathes, never everywhere at once
    float breath = 0.85 + 0.15 * sin(0.8 * time2 + 9.0 * current.y + 7.0 * current.x);
    float heat = (crust.r * (0.65 + 0.55 * river) + 0.55 * river * crust.b * crust.b) * breath + flare;

    // Rock, then dark red, orange and yellow as it gets hotter
    vec3 rock = vec3(0.085, 0.060, 0.055) * (0.25 + 1.3 * crust.g);
    vec3 melt = vec3(1.35 * heat, 0.62 * heat * heat, 0.16 * heat * heat * heat * heat);
    color = vec4(rock + melt * (0.75 + 0.4 * crust.g), 1.0);
}
