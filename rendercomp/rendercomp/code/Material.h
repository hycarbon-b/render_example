//
//  Material.h
//  Raytracer
//
//  Created by Piotr Didyk on 14.07.21.
//

class ImageReader;
#ifndef Material_h
#define Material_h

#include "glm/glm.hpp"

/**
 Structure describing a material of an object
 */
struct Material{
    glm::vec3 ambient = glm::vec3(0.0);
    glm::vec3 diffuse = glm::vec3(1.0);
    glm::vec3 specular = glm::vec3(0.0);
    float shininess = 0.0;

    float reflectivity = 0.0;

    bool refractive = false;
    float refractive_idx = 1.0;

    float absorption = 0.0;

    bool use_checkerboard = false;

    glm::vec2 textureRepeat = glm::vec2(1.0f);

    const ImageReader *colorTexture = nullptr;
    const ImageReader *normalTexture = nullptr;
    const ImageReader *aoTxture = nullptr;
    const ImageReader *roughnessTexture = nullptr;
};

#endif /* Material_h */
