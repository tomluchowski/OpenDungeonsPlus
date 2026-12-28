#version 330 core
#extension GL_ARB_explicit_uniform_location : enable

uniform mat4 worldViewProjMatrix;
uniform mat4 worldMatrix;
layout (location = 0) in vec4 position;
layout (location = 8) in vec2 uv_0;

out vec2 out_UV0;
out vec3 FragPos;

void main()
{
    gl_Position = worldViewProjMatrix * position;
    FragPos = (worldMatrix * position).xyz;
    out_UV0 = uv_0;
}
