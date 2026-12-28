#version 330 core
#extension GL_ARB_explicit_uniform_location : enable

#define NB_LIGHTS 4

uniform mat4 projectionMatrix;
uniform mat4 viewMatrix;
uniform mat4 worldMatrix;
uniform vec4 cameraPosition;
uniform vec4 ambientLightColour;
uniform vec4 lightPos[NB_LIGHTS];
uniform vec4 lightDiffuseColour[NB_LIGHTS];
uniform vec4 lightAttenuation[NB_LIGHTS];
layout (location = 0) in vec4 position;

out vec2 mapPos;
out vec3 toCamera;
out vec3 lighting;
// Where the light comes from, all lights together, each as long as it is bright
out vec3 lightDir;

void main()
{
    vec4 P = worldMatrix * position;
    gl_Position = projectionMatrix * viewMatrix * P;
    mapPos = P.xy;
    toCamera = cameraPosition.xyz - P.xyz;

    // The lights are worked out per corner: tiles are small, and it is much cheaper than per pixel
    lighting = ambientLightColour.rgb;
    lightDir = vec3(0.0);
    for(int i = 0; i < NB_LIGHTS; ++i)
    {
        vec3 toLight = lightPos[i].xyz - P.xyz * lightPos[i].w;
        float dist = max(length(toLight), 0.001);
        toLight /= dist;
        // x is the range, yzw the constant, linear and quadratic factors
        vec4 att = lightAttenuation[i];
        float falloff = lightPos[i].w > 0.0 ?
            step(dist, att.x) / max(att.y + dist * (att.z + dist * att.w), 0.001) : 1.0;
        vec3 light = lightDiffuseColour[i].rgb * falloff;
        lighting += light * max(toLight.z, 0.0);
        lightDir += toLight * dot(light, vec3(0.333));
    }
}
