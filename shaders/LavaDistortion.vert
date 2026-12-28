#version 330 core
#extension GL_ARB_explicit_uniform_location : enable

uniform mat4 projectionMatrix;
uniform mat4 viewMatrix;
uniform mat4 worldMatrix;
uniform float time1;
layout (location = 0) in vec4 position;

out vec3 FragPos;

void main()
{
    vec3 P = (worldMatrix * position).xyz;

    // The pattern follows the ground, not the swell, so that it does not slide around
    FragPos = P;

    // Thick, slow swell. It only depends on the world position, so tiles stay joined.
    P.z += 0.035 * sin(0.7 * time1 + 1.3 * P.x + 0.6 * P.y)
         + 0.025 * sin(0.45 * time1 - 0.8 * P.x + 1.7 * P.y);
    gl_Position = projectionMatrix * viewMatrix * vec4(P, 1.0);
}
