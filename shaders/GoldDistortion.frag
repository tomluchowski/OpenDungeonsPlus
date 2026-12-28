#version 330  core


uniform sampler2D decalmap;
uniform sampler2D normalmap;
// Red: stars. Green: when each lights up. Blue: noise.
uniform sampler2D glintmap;

uniform vec4 ambientLightColour;
uniform vec4 lightDiffuseColour; 
uniform vec4 lightSpecularColour;
uniform vec4 lightPos;
uniform vec4 cameraPosition;
uniform vec4 diffuseSurface;
uniform bool shadowingEnabled;
uniform float time;
in vec2 out_UV0;
in vec2 out_UV1;
in vec3 FragPos;
in mat3 TBN;
 
out vec4 color;

void main (void)  
{  
    vec3 texelColor = texture(decalmap, out_UV0.st).rgb;
    // compute Normal
    vec3 Normal = texture(normalmap, out_UV1.st).rgb;
    Normal.xyz = 2 * Normal.xyz - (1.0,1.0,1.0);
    Normal =  normalize(TBN * Normal); 
    
    
    // compute lightDir
    vec3 lightDir =  normalize(lightPos.xyz - FragPos*lightPos.w);
    
    
    // compute Specular
    vec3 viewDirection =  normalize( cameraPosition.xyz - FragPos);
    vec3 reflectedLightDirection =  normalize(reflect(-1.0*lightDir.xyz,Normal));
    float spec =  max(dot(reflectedLightDirection, viewDirection ), 0.0) ;
    spec = pow(spec,16);    
    vec3 specular = spec * lightSpecularColour.rgb; 
    
    
    // compute Diffuse
    float diff = max(dot(lightDir,Normal), 0.0);
    vec3 diffuse = diff * lightDiffuseColour.rgb;
    vec3 result;
    
    
    // precompute the lighting term
    vec3 lightingTerm =  (diffuse + specular + ambientLightColour.rgb/2.0 );
    
    if(diffuseSurface.rgb != vec3(1.0,1.0,1.0))
        result =  lightingTerm * mix(texelColor, diffuseSurface.rgb,0.5);
    else
        result =  lightingTerm * texelColor;

    // The ore is painted in much stronger colours than the rock around it. It shines by itself:
    // bright bands sweep over it, and stars light up here and there, as if a facet had caught
    // the light. Tiles out of sight are given a dark diffuse colour, and shine less.
    vec3 glints = texture(glintmap, out_UV0.st).rgb;
    float ore = clamp(4.0 * (texelColor.r - texelColor.b) - 1.2, 0.0, 1.0);
    float seen = mix(0.45, 1.0, step(0.5, diffuseSurface.r));
    float across = dot(FragPos, vec3(0.37, 0.61, 0.23));
    float wave = fract(0.30 * time + glints.g + across);
    float star = glints.r * max(1.0 - 6.0 * abs(wave - 0.17), 0.0);
    float shine = max(sin(1.6 * time + 5.0 * glints.b + 2.5 * across), 0.0);
    shine *= shine * shine;
    result += seen * (ore * (0.12 + 0.75 * shine) * texelColor + (0.4 + 1.2 * ore) * star);

    color = vec4(result.xyz,  1.0);
       
}    
