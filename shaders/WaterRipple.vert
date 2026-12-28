#version 330 core
#extension GL_ARB_explicit_uniform_location : enable

uniform mat4 worldViewProjMatrix;
layout (location = 0) in vec4 position;
layout (location = 3) in vec4 colour;
layout (location = 8) in vec2 uv_0;

out vec4 tint;
out vec2 out_UV0;
out vec2 mapPos;

void main()
{
    gl_Position = worldViewProjMatrix * position;
    tint = colour;
    out_UV0 = uv_0;
    // The rings are placed in the world directly
    mapPos = position.xy;
}
