/**
@file main.cpp
*/

#include <iostream>
#include <fstream>
#include <sstream>
#include <string>
#include <stdexcept>
#include <algorithm>
#include <cmath>
#include <ctime>
#include <vector>
#include "glm/glm.hpp"
#include "glm/gtx/transform.hpp"

#include "Image.h"
#include "Material.h"
#include "ImageReader.h"

using namespace std;

int MAX_DEPTH = 3;
float RAY_EPSILON = 1e-2f;
bool GAMMA_DECODING = true;
bool NORMAL_MAPPING = true;
bool AO_MAPPING = true;
bool ROUGHNESS_MAPPING = true;

/**
 Class representing a single ray.
 */
class Ray {
  public:
    glm::vec3 origin;    ///< Origin of the ray
    glm::vec3 direction; ///< Direction of the ray
                         /**
                          Contructor of the ray
                          @param origin Origin of the ray
                          @param direction Direction of the ray
                          */
    Ray(glm::vec3 origin, glm::vec3 direction) : origin(origin), direction(direction) {
    }
};

class Object;

/**
 Structure representing the even of hitting an object
 */
struct Hit {
    bool hit = false;                         ///< Boolean indicating whether there was or there was no intersection with an object
    glm::vec3 normal = glm::vec3(0.0f);       ///< Normal vector of the intersected object at the intersection point
    glm::vec3 intersection = glm::vec3(0.0f); ///< Point of Intersection
    float distance = INFINITY;                ///< Distance from the origin of the ray to the intersection point
    Object *object = NULL;                    ///< A pointer to the intersected object

    glm::vec2 uv = glm::vec2(0.0f);
    bool hasUV = false;

    float lambda1 = 0.0f;
    float lambda2 = 0.0f;
    float lambda3 = 0.0f;
};

glm::vec3 checkerboard(glm::vec2 uv, int n) {

    int iu = (int)floor(n * uv.x);
    int iv = (int)floor(n * uv.y);

    if ((iu + iv) % 2 == 0)
        return glm::vec3(1.0f);

    return glm::vec3(0.0f);
}

glm::vec3 sampleTexture(const ImageReader &texture, glm::vec2 uv, glm::vec2 repeat) {

    uv = uv * repeat;

    uv.x = uv.x - floor(uv.x);
    uv.y = uv.y - floor(uv.y);

    int W = texture.width();
    int H = texture.height();

    int w = (int)floor(uv.x * W);
    int h = (int)floor(uv.y * H);

    w = glm::clamp(w, 0, W - 1);
    h = glm::clamp(h, 0, H - 1);

    return texture.getPixel(w, h);
}
/**
 General class for the object
 */
class Object {

  public:
    glm::vec3 color;   ///< Color of the object
    Material material; ///< Structure describing the material of the object

    glm::mat4 transformationMatrix;
    glm::mat4 inverseTransformationMatrix;
    glm::mat4 normalMatrix;

    Object() {
        transformationMatrix = glm::mat4(1.0f);
        inverseTransformationMatrix = glm::mat4(1.0f);
        normalMatrix = glm::mat4(1.0f);
    }
    /** A function computing an intersection, which returns the structure Hit */
    virtual Hit intersect(Ray ray) = 0;

    /** Function that returns the material struct of the object*/
    Material getMaterial() {
        return material;
    }
    /** Function that set the material
     @param material A structure describing the material of the object
    */
    void setMaterial(Material material) {
        this->material = material;
    }

    void setTransformation(glm::mat4 transformation) {
        transformationMatrix = transformation;
        inverseTransformationMatrix = glm::inverse(transformationMatrix);
        normalMatrix = glm::transpose(inverseTransformationMatrix);
    }
};

class Triangle : public Object {
  private:
    glm::vec3 A;
    glm::vec3 B;
    glm::vec3 C;

  public:
    Triangle(glm::vec3 a,
             glm::vec3 b,
             glm::vec3 c,
             Material material)
        : A(a), B(b), C(c) {
        this->material = material;
    }

    Hit intersect(Ray ray) {
        Hit hit;
        hit.hit = false;

        glm::vec3 BA = B - A;
        glm::vec3 CA = C - A;

        // normal
        glm::vec3 n = glm::cross(BA, CA);
        glm::vec3 normal = glm::normalize(n);

        // ray-plane intersection
        float dn = glm::dot(ray.direction, normal);

        if (std::abs(dn) < 1e-6f)
            return hit;

        // t = ((A-o) · n) / (d · n)
        float t = glm::dot(A - ray.origin, normal) / dn;

        if (t <= 0.0f)
            return hit;

        // intersection point with the plane
        glm::vec3 P = ray.origin + t * ray.direction;

        // barycentric coordinates
        float sqrt_n = glm::dot(n, n);

        glm::vec3 n1 = glm::cross(P - C, B - C);
        float lambda1 = glm::dot(n, n1 / sqrt_n);

        glm::vec3 n2 = glm::cross(P - A, C - A);
        float lambda2 = glm::dot(n, n2 / sqrt_n);

        glm::vec3 n3 = glm::cross(P - B, A - B);
        float lambda3 = glm::dot(n, n3 / sqrt_n);

        // check whether P is inside triangle
        if (lambda1 < 0.0f || lambda1 > 1.0 ||
            lambda2 < 0.0f || lambda2 > 1.0 ||
            lambda3 < 0.0f || lambda3 > 1.0)
            return hit;

        hit.hit = true;
        hit.intersection = P;
        hit.normal = normal;
        hit.distance = t;
        hit.object = this;

        // barycentric weights
        hit.lambda1 = lambda1;
        hit.lambda2 = lambda2;
        hit.lambda3 = lambda3;

        return hit;
    }
};

/**
 * Structure storing the result of a ray-AABB intersection test
 */
struct BoxHit {
    bool hit;
    float distance;
};

class AABB {
  private:
    glm::vec3 min; // (xmin, ymin, zmin)
    glm::vec3 max; // (xmax, ymax, zmax)

    bool isInsideSlab(float origin, float direction,
                      float min, float max,
                      float &t_min, float &t_max);

  public:
    AABB(glm::vec3 min, glm::vec3 max) {
        this->min = min;
        this->max = max;
    }

    BoxHit intersect(Ray ray);
};

bool AABB::isInsideSlab(float origin, float direction,
                        float min, float max,
                        float &t_min, float &t_max) {

    // ray parallel
    if (std::abs(direction) < 1e-6f) {

        // ray parallel and outside
        if (origin < min || origin > max)
            return false;

        // ray parallel and inside
        t_min = -INFINITY;
        t_max = INFINITY;
        return true;
    }

    float t1 = (min - origin) / direction;
    float t2 = (max - origin) / direction;

    t_min = glm::min(t1, t2);
    t_max = glm::max(t1, t2);

    return true;
}

BoxHit AABB::intersect(Ray ray) {
    BoxHit hit;
    hit.hit = false;

    float tx_min, tx_max;
    float ty_min, ty_max;
    float tz_min, tz_max;

    // compute intersection for each axis
    if (!isInsideSlab(ray.origin.x, ray.direction.x, min.x, max.x, tx_min, tx_max) ||
        !isInsideSlab(ray.origin.y, ray.direction.y, min.y, max.y, ty_min, ty_max) ||
        !isInsideSlab(ray.origin.z, ray.direction.z, min.z, max.z, tz_min, tz_max))
        return hit;

    float t_min = glm::max(tx_min, glm::max(ty_min, tz_min));
    float t_max = glm::min(tx_max, glm::min(ty_max, tz_max));

    // intervals do not overlap
    if (t_min > t_max)
        return hit;

    // box behind ray
    if (t_max < 0.0f)
        return hit;

    hit.hit = true;
    hit.distance = t_min;

    return hit;
}

/**
 * Node of BVH
 */
struct AABB_Tree {
    AABB *box;
    AABB_Tree *left = NULL;
    AABB_Tree *right = NULL;
    vector<int> faces;
};

class Mesh : public Object {
  private:
    vector<glm::vec3> vertices;
    vector<glm::ivec3> faces;

    vector<glm::vec3> normals;
    vector<glm::ivec3> faces_n;
    vector<glm::vec2> texcoords;
    vector<glm::ivec3> faces_uv;

    AABB_Tree *tree;

    void readMesh(const char *path);
    void computeTree(AABB_Tree *node, vector<int> faces);
    Hit intersect(Ray ray, AABB_Tree *node);

    float getCentroid(int face_idx, int axis);

  public:
    Mesh(const char *path, Material material) {
        this->material = material;
        tree = NULL;
        readMesh(path);
    }

    void transform(glm::mat4 matrix);

    Hit intersect(Ray ray);
};

void Mesh::readMesh(const char *path) {

    ifstream file(path);

    if (!file.is_open()) {
        throw runtime_error(string("Could not open ") + path);
    }

    string line;
    while (getline(file, line)) {
        istringstream input(line);
        string type;
        input >> type;

        if (type == "v") {
            float x, y, z;
            if (!(input >> x >> y >> z))
                throw runtime_error("Invalid OBJ vertex");
            vertices.push_back(glm::vec3(x, y, z));
        } else if (type == "vn") {
            float x, y, z;
            if (!(input >> x >> y >> z))
                throw runtime_error("Invalid OBJ normal");
            normals.push_back(glm::vec3(x, y, z));
        } else if (type == "vt") {
            float u, v;
            if (!(input >> u >> v))
                throw runtime_error("Invalid OBJ UV");
            texcoords.push_back(glm::vec2(u, v));
        } else if (type == "f") {
            glm::ivec3 face(-1), face_n(-1), face_uv(-1);

            // Triangulated OBJ: v, v/vt, v//vn or v/vt/vn.
            for (int i = 0; i < 3; i++) {
                string token;
                if (!(input >> token))
                    throw runtime_error("Invalid OBJ face");

                size_t slash1 = token.find('/');
                size_t slash2 = slash1 == string::npos ? string::npos : token.find('/', slash1 + 1);

                string vi = token.substr(0, slash1);
                face[i] = stoi(vi) - 1;

                if (slash1 != string::npos) {
                    string ti = token.substr(slash1 + 1, slash2 == string::npos ? string::npos : slash2 - slash1 - 1);
                    if (!ti.empty())
                        face_uv[i] = stoi(ti) - 1;
                }
                if (slash2 != string::npos) {
                    string ni = token.substr(slash2 + 1);
                    if (!ni.empty())
                        face_n[i] = stoi(ni) - 1;
                }

                if (face[i] < 0 || face[i] >= (int)vertices.size() ||
                    face_uv[i] < -1 || face_uv[i] >= (int)texcoords.size() ||
                    face_n[i] < -1 || face_n[i] >= (int)normals.size())
                    throw runtime_error("Invalid or unsupported OBJ index");
            }
            string extra;
            if (input >> extra && extra[0] != '#')
                throw runtime_error("OBJ must be triangulated");

            faces.push_back(face);
            faces_n.push_back(face_n);
            faces_uv.push_back(face_uv);
        }
    }
    cout << "Vertices: " << vertices.size() << endl;
    cout << "Triangles: " << faces.size() << endl;

    file.close();
}

float Mesh::getCentroid(int face_idx, int axis) {

    glm::ivec3 face = faces[face_idx];

    glm::vec3 centroid =
        (vertices[face.x] +
         vertices[face.y] +
         vertices[face.z]) /
        3.0f;

    return centroid[axis];
}

void Mesh::computeTree(AABB_Tree *node, vector<int> face_indices) {

    glm::vec3 min(INFINITY);
    glm::vec3 max(-INFINITY);

    // compute the bounding box
    for (int i = 0; i < face_indices.size(); i++) {

        int face_idx = face_indices[i];

        glm::ivec3 face = faces[face_idx];

        glm::vec3 A = vertices[face.x];
        glm::vec3 B = vertices[face.y];
        glm::vec3 C = vertices[face.z];

        // expand to include current
        min = glm::min(min, glm::min(A, glm::min(B, C)));
        max = glm::max(max, glm::max(A, glm::max(B, C)));
    }

    node->box = new AABB(min, max);

    // splitting until node contains few triangles
    if (face_indices.size() <= 4) {
        node->faces = face_indices;
        return;
    }

    // find the longest axis of the box
    glm::vec3 size = max - min;
    int axis = 0;

    if (size.y > size.x)
        axis = 1;

    if (size.z > size[axis])
        axis = 2;

    // compute the mean og the triangle centroids along longest axis
    float split = 0.0f;

    for (int i = 0; i < face_indices.size(); i++) {

        split += getCentroid(face_indices[i], axis);
    }

    split /= face_indices.size();

    // split triangles according to centroid
    vector<int> left_faces;
    vector<int> right_faces;

    for (int i = 0; i < face_indices.size(); i++) {

        int face_idx = face_indices[i];

        if (getCentroid(face_idx, axis) < split)
            left_faces.push_back(face_idx);
        else
            right_faces.push_back(face_idx);
    }

    // stop if split does not separate triangles
    if (left_faces.empty() || right_faces.empty()) {
        node->faces = face_indices;
        return;
    }

    // create child nodes
    node->left = new AABB_Tree();
    node->right = new AABB_Tree();

    computeTree(node->left, left_faces);
    computeTree(node->right, right_faces);
}

Hit Mesh::intersect(Ray ray, AABB_Tree *node) {

    Hit closest_hit;
    closest_hit.hit = false;
    closest_hit.distance = INFINITY;

    if (node == NULL)
        return closest_hit;

    // test ray with box
    BoxHit box_hit = node->box->intersect(ray);

    // ray misses box
    if (!box_hit.hit)
        return closest_hit;

    // check whether node is a leaf
    if (node->left == NULL && node->right == NULL) {

        for (int i = 0; i < node->faces.size(); i++) {

            int face_idx = node->faces[i];

            glm::ivec3 face = faces[face_idx];

            glm::vec3 A = vertices[face.x];
            glm::vec3 B = vertices[face.y];
            glm::vec3 C = vertices[face.z];

            Triangle triangle(A, B, C, material);

            Hit hit = triangle.intersect(ray);

            if (hit.hit && hit.distance < closest_hit.distance) {

                // Interpolate the OBJ normals and UVs using barycentric weights.
                glm::ivec3 fn = faces_n[face_idx];
                if (fn.x >= 0 && fn.y >= 0 && fn.z >= 0) {
                    glm::vec3 N = hit.lambda1 * normals[fn.x] +
                                  hit.lambda2 * normals[fn.y] +
                                  hit.lambda3 * normals[fn.z];
                    if (glm::length(N) > 1e-6f)
                        hit.normal = glm::normalize(N);
                }

                glm::ivec3 ft = faces_uv[face_idx];
                if (ft.x >= 0 && ft.y >= 0 && ft.z >= 0) {
                    glm::vec2 uvA = texcoords[ft.x];
                    glm::vec2 uvB = texcoords[ft.y];
                    glm::vec2 uvC = texcoords[ft.z];
                    hit.uv = hit.lambda1 * uvA +
                             hit.lambda2 * uvB +
                             hit.lambda3 * uvC;
                    hit.hasUV = true;

                    // Normal mapping from the last assignment, adapted to mesh UVs.
                    if (NORMAL_MAPPING && material.normalTexture != nullptr) {
                        glm::vec2 duv1 = uvB - uvA;
                        glm::vec2 duv2 = uvC - uvA;
                        float det = duv1.x * duv2.y - duv1.y * duv2.x;

                        if (std::abs(det) > 1e-6f) {
                            glm::vec3 N = hit.normal;
                            glm::vec3 T = ((B - A) * duv2.y - (C - A) * duv1.y) / det;
                            glm::vec3 BT = ((C - A) * duv1.x - (B - A) * duv2.x) / det;
                            T = T - glm::dot(T, N) * N;

                            if (glm::length(T) > 1e-6f) {
                                T = glm::normalize(T);
                                float sign = glm::dot(glm::cross(N, T), BT) < 0.0f ? -1.0f : 1.0f;
                                BT = sign * glm::normalize(glm::cross(N, T));

                                glm::vec3 rgb = sampleTexture(
                                    *material.normalTexture,
                                    hit.uv,
                                    material.textureRepeat);
                                glm::vec3 tangentNormal = glm::normalize(
                                    2.0f * rgb - glm::vec3(1.0f));
                                glm::mat3 TBN(T, BT, N);
                                hit.normal = glm::normalize(TBN * tangentNormal);
                            }
                        }
                    }
                }
                hit.object = this;
                closest_hit = hit;
            }
        }

        return closest_hit;
    }

    Hit left_hit = intersect(ray, node->left);
    Hit right_hit = intersect(ray, node->right);

    if (left_hit.hit && left_hit.distance < closest_hit.distance)
        closest_hit = left_hit;

    if (right_hit.hit && right_hit.distance < closest_hit.distance)
        closest_hit = right_hit;

    return closest_hit;
}

/**
 * Transforms all vertices and builds AABB tree
 */
void Mesh::transform(glm::mat4 matrix) {

    for (int i = 0; i < vertices.size(); i++) {

        vertices[i] = glm::vec3(
            matrix * glm::vec4(vertices[i], 1.0f));
    }

    glm::mat4 normalMatrix = glm::transpose(glm::inverse(matrix));
    for (int i = 0; i < normals.size(); i++) {
        normals[i] = glm::normalize(glm::vec3(normalMatrix * glm::vec4(normals[i], 0.0f)));
    }

    if (faces.empty())
        return;

    vector<int> face_indices;

    for (int i = 0; i < faces.size(); i++) {
        face_indices.push_back(i);
    }

    tree = new AABB_Tree();
    computeTree(tree, face_indices);
}

Hit Mesh::intersect(Ray ray) {

    Hit closest_hit;
    closest_hit.hit = false;
    closest_hit.distance = INFINITY;

    if (tree == NULL)
        return closest_hit;

    closest_hit = intersect(ray, tree);

    if (closest_hit.hit)
        closest_hit.object = this;

    return closest_hit;
}

/**
 Light class
 */
class Light {
  public:
    glm::vec3 position;
    glm::vec3 color;

    bool isSpot = false;

    glm::vec3 direction;
    float spotAngle = 0.0f;
    float spotBlend = 0.0f;

    bool isArea = false;
    float radius = 0.0f;
    int samples = 16;

    Light(glm::vec3 position) : position(position) {
        color = glm::vec3(1.0);
    }

    Light(glm::vec3 position, glm::vec3 color)
        : position(position), color(color) {
    }

    Light(glm::vec3 position, glm::vec3 color,
          glm::vec3 direction, float spotAngle,
          float spotBlend)
        : position(position), color(color) {

        this->isSpot = true;
        this->direction = glm::normalize(direction);
        this->spotAngle = spotAngle;
        this->spotBlend = spotBlend;
    }

    Light(glm::vec3 position, glm::vec3 color,
          glm::vec3 direction, float radius)
        : position(position), color(color) {

        this->isArea = true;
        this->direction = glm::normalize(direction);
        this->radius = radius;
    }

    glm::vec3 samplePosition(int i) {

        if (!isArea)
            return position;

        glm::vec3 helper =
            std::abs(direction.y) < 0.99f ? glm::vec3(0.0f, 1.0f, 0.0f) : glm::vec3(1.0f, 0.0f, 0.0f);

        glm::vec3 T = glm::normalize(
            glm::cross(direction, helper));

        glm::vec3 B = glm::normalize(
            glm::cross(direction, T));

        float r = radius * sqrt(
                               (i + 0.5f) / samples);

        float theta = i * 2.39996323f;

        return position +
               r * cos(theta) * T +
               r * sin(theta) * B;
    }
};

vector<Light *> lights; ///< A list of lights in the scene
glm::vec3 ambient_light(0.3f);
vector<Object *> objects; ///< A list of all objects in the scene

/** Function for computing color of an object according to the Phong Model
 @param point A point belonging to the object for which the color is computer
 @param normal A normal vector the the point
 @param view_direction A normalized direction from the point to the viewer/camera
 @param material A material structure representing the material of the object
*/
glm::vec3 PhongModel(glm::vec3 point, glm::vec3 normal, glm::vec3 view_direction, Material material) {

    glm::vec3 color(0.0);

    for (int i = 0; i < lights.size(); i++) {

        int samples = lights[i]->isArea ? lights[i]->samples : 1;

        for (int k = 0; k < samples; k++) {

            glm::vec3 light =
                lights[i]->samplePosition(k) - point;
            float l_distance = glm::length(light);
            // l = norm direction from p to light
            glm::vec3 l = glm::normalize(light);

            // ex Shadow Ray
            float transmission = 1.0f;
            bool blocked = false;

            glm::vec3 shadow_o = point + RAY_EPSILON * l;

            Ray shadow_ray(shadow_o, l);

            for (int j = 0; j < objects.size(); j++) {

                Hit shadow_hit = objects[j]->intersect(shadow_ray);

                if (!shadow_hit.hit || shadow_hit.distance >= l_distance)
                    continue;

                Material shadow_material = objects[j]->getMaterial();

                // opaque object
                if (!shadow_material.refractive) {

                    blocked = true;
                    break;
                }

                // refractive object
                glm::vec3 inside_o = shadow_hit.intersection + RAY_EPSILON * l;

                Ray inside_ray(inside_o, l);

                Hit exit_hit = objects[j]->intersect(inside_ray);

                if (exit_hit.hit) {

                    float d = glm::length(
                        exit_hit.intersection -
                        shadow_hit.intersection);

                    float t = exp(-shadow_material.absorption * d);

                    transmission *= t;
                }
            }

            if (blocked)
                continue;

            // distance attenuation:
            float distance = glm::max(l_distance, 1.0f);
            float attenuation = 1.0f / (distance * distance);

            // Area light emission and sample weight
            if (lights[i]->isArea) {

                float cos_light = glm::max(
                    glm::dot(lights[i]->direction, -l),
                    0.0f);

                attenuation *= cos_light / samples;
            }

            // Spotlight angular attenuation
            if (lights[i]->isSpot) {

                float outer = glm::radians(
                    lights[i]->spotAngle / 2.0f);

                float inner = outer *
                              (1.0f - lights[i]->spotBlend);

                float cos_theta = glm::dot(
                    lights[i]->direction, -l);

                float cos_outer = cos(outer);
                float cos_inner = cos(inner);

                if (cos_theta < cos_outer)
                    continue;

                float spotFactor = 1.0f;

                if (cos_inner > cos_outer) {
                    spotFactor = glm::smoothstep(
                        cos_outer,
                        cos_inner,
                        cos_theta);
                }

                attenuation *= spotFactor;
            }

            // cos = <n,l>
            float cos = glm::dot(normal, l);
            cos = glm::max(cos, 0.0f); // light behind

            // diffuse
            glm::vec3 diffuse =
                material.diffuse *
                cos * lights[i]->color *
                attenuation *
                transmission;

            // Compute specular reflection only if the light is on the visible side of the surface
            if (cos > 0.0f) {
                // norm reflected light vector
                // r = 2 * n * <n,l> - l
                glm::vec3 r = glm::reflect(-l, normal);

                float cos_alpha = glm::dot(r, view_direction);
                cos_alpha = glm::max(cos_alpha, 0.0f); // Negative values must not contribute

                // specular
                glm::vec3 specular =
                    material.specular *
                    pow(cos_alpha, material.shininess) *
                    lights[i]->color *
                    attenuation *
                    transmission;

                color += specular;
            }
            color += diffuse;
        } // samples
    } // lights

    color += material.ambient * ambient_light;
    // The final color has to be clamped so the values do not go beyond 0 and 1.
    // color = glm::clamp(color, glm::vec3(0.0), glm::vec3(1.0));
    return color;
}

/**
 Reflection
 */
// forward declaration
glm::vec3 trace_ray(Ray ray, int depth);

glm::vec3 reflection(glm::vec3 point,
                     glm::vec3 normal,
                     glm::vec3 incident,
                     int depth) {

    glm::vec3 reflected_d =
        glm::reflect(incident, normal);

    glm::vec3 reflected_o =
        point + RAY_EPSILON * reflected_d;

    Ray reflected_ray(
        reflected_o,
        reflected_d);

    return trace_ray(
        reflected_ray,
        depth + 1);
}

/**
 Fresnel
 */
float fresnel(glm::vec3 incident, glm::vec3 n, float n1, float n2) {

    float cos_theta1 = -glm::dot(incident, n);
    cos_theta1 = glm::clamp(cos_theta1, 0.0f, 1.0f);

    float sin2_theta1 = 1.0f - cos_theta1 * cos_theta1;

    float eta = n1 / n2;

    float sin2_theta2 = eta * eta * sin2_theta1;

    // total internal reflection
    if (sin2_theta2 > 1.0f)
        return 1.0f;

    float cos_theta2 = sqrt(1.0f - sin2_theta2);

    float r1 =
        (n1 * cos_theta1 - n2 * cos_theta2) /
        (n1 * cos_theta1 + n2 * cos_theta2);

    r1 *= r1;

    float r2 =
        (n1 * cos_theta2 - n2 * cos_theta1) /
        (n1 * cos_theta2 + n2 * cos_theta1);

    r2 *= r2;

    return 0.5f * (r1 + r2);
}

/**
 Functions that computes a color along the ray
 @param ray Ray that should be traced through the scene
 @return Color at the intersection point
 */
glm::vec3 trace_ray(Ray ray, int depth) {

    Hit closest_hit;

    closest_hit.hit = false;
    closest_hit.distance = INFINITY;

    for (int k = 0; k < objects.size(); k++) {
        Hit hit = objects[k]->intersect(ray);
        if (hit.hit && hit.distance < closest_hit.distance)
            closest_hit = hit;
    }

    glm::vec3 color(0.0);

    if (closest_hit.hit) {

        Material material = closest_hit.object->getMaterial();

        // color texture mapping
        if (closest_hit.hasUV && material.colorTexture != nullptr) {

            material.diffuse = sampleTexture(
                *material.colorTexture,
                closest_hit.uv,
                material.textureRepeat);

            if (GAMMA_DECODING && !material.colorTexture->isHDR()) {

                material.diffuse = glm::pow(
                    material.diffuse,
                    glm::vec3(2.2f));
            }

            material.ambient = material.diffuse;

        } else if (closest_hit.hasUV && material.use_checkerboard) {

            material.diffuse = checkerboard(closest_hit.uv, 8);
        }

        // AO mapping
        if (closest_hit.hasUV && AO_MAPPING && material.aoTxture != nullptr) {

            float ao = sampleTexture(
                           *material.aoTxture,
                           closest_hit.uv,
                           material.textureRepeat)
                           .r;

            material.ambient *= ao;
        }

        // Roughness mapping
        if (closest_hit.hasUV && ROUGHNESS_MAPPING && material.roughnessTexture != nullptr) {

            float roughness = sampleTexture(
                                  *material.roughnessTexture,
                                  closest_hit.uv,
                                  material.textureRepeat)
                                  .r;

            roughness = glm::clamp(roughness, 0.05f, 1.0f);

            material.shininess = 0.5f / pow(roughness, 4.0f) - 0.5f;
        }

        glm::vec3 norm_ray_d = glm::normalize(ray.direction);

        // local illumination
        color = PhongModel(
            closest_hit.intersection,
            closest_hit.normal,
            glm::normalize(-ray.direction),
            material);

        if (!material.refractive && material.reflectivity > 0.0f && depth < MAX_DEPTH) {
            glm::vec3 reflected = reflection(
                closest_hit.intersection, closest_hit.normal, norm_ray_d, depth);
            color = glm::mix(color, reflected, material.reflectivity);
        }

        // refraction
        if (material.refractive && depth < MAX_DEPTH) {

            glm::vec3 n = closest_hit.normal;

            bool enter = glm::dot(norm_ray_d, n) < 0.0f;

            float n1, n2;

            if (enter) {

                // air->glass
                n1 = 1.0f;
                n2 = material.refractive_idx;
            } else {

                // glass->air
                n = -n;
                n1 = material.refractive_idx;
                n2 = 1.0f;
            }

            float eta = n1 / n2;

            // reflection
            glm::vec3 reflected_color =
                reflection(
                    closest_hit.intersection,
                    closest_hit.normal,
                    norm_ray_d,
                    depth);

            // refraction
            float FR = fresnel(norm_ray_d, n, n1, n2);
            float FT = 1.0f - FR;

            glm::vec3 refracted_d =
                glm::refract(
                    norm_ray_d,
                    n,
                    eta);

            // combine
            if (glm::length(refracted_d) > 0.0f) {

                refracted_d = glm::normalize(refracted_d);

                glm::vec3 refracted_o =
                    closest_hit.intersection +
                    RAY_EPSILON *
                        refracted_d;

                Ray refracted_ray(refracted_o, refracted_d);

                glm::vec3 refracted_color =
                    trace_ray(refracted_ray, depth + 1);

                color = FR * reflected_color + FT * refracted_color;

            } else {

                // total internal reflection
                color = reflected_color;
            }
        }

    } else {

        color = glm::vec3(0.0, 0.0, 0.0);
    }
    return color;
}

/**
 Tone Mapping
 */
glm::vec3 toneMapping(glm::vec3 intensity) {
    intensity = glm::max(intensity, glm::vec3(0.0f));

    glm::vec3 map =
        intensity / (glm::vec3(1.0f) + intensity);

    return glm::pow(
        map,
        glm::vec3(1.0f / 2.2f));
}
/**
 Function defining the scene
 */
void sceneDefinition() {

    // Wall material
    Material wall;
    wall.diffuse = glm::vec3(0.48515f, 0.46208f, 0.41254f);
    wall.ambient = glm::vec3(0.02f);
    wall.specular = glm::vec3(0.04f);
    wall.shininess = 3.2f;

    // Floor material
    Material floor;
    floor.diffuse = glm::vec3(0.55834f, 0.52712f, 0.46778f);
    floor.ambient = glm::vec3(0.02f);
    floor.specular = glm::vec3(0.04f);
    floor.shininess = 11.15f;

    // Ceiling material
    Material ceiling;
    ceiling.diffuse = glm::vec3(0.37626f, 0.35640f, 0.31399f);
    ceiling.ambient = glm::vec3(0.02f);
    ceiling.specular = glm::vec3(0.04f);
    ceiling.shininess = 2.08f;

    // Skylight frame
    Material aluminium;
    aluminium.diffuse = glm::vec3(0.03675f, 0.04025f, 0.042f);
    aluminium.ambient = glm::vec3(0.02f);
    aluminium.specular = glm::vec3(0.04f);
    aluminium.shininess = 17.53f;

    // Bronze-grey joints
    Material joint;
    joint.diffuse = glm::vec3(0.17f, 0.155f, 0.135f);
    joint.ambient = glm::vec3(0.02f);
    joint.specular = glm::vec3(0.04f);
    joint.shininess = 6.0f;

    // Opal diffuser
    Material diffuser;
    diffuser.diffuse = glm::vec3(1.0f, 0.89f, 0.73f);
    diffuser.ambient = glm::vec3(0.02f);
    diffuser.specular = glm::vec3(0.04f);
    diffuser.shininess = 14.33f;

    // Blender Z-up to Y-up
    glm::mat4 blenderToWorld = glm::rotate(
        glm::radians(-90.0f),
        glm::vec3(1.0f, 0.0f, 0.0f));

    // Back wall
    Mesh *back = new Mesh(
        "geometry/architecture/back.obj", wall);

    back->transform(blenderToWorld);
    objects.push_back(back);

    // Left wall
    Mesh *left = new Mesh(
        "geometry/architecture/left.obj", wall);

    left->transform(blenderToWorld);
    objects.push_back(left);

    // Floor
    Mesh *floorMesh = new Mesh(
        "geometry/architecture/floor.obj", floor);

    floorMesh->transform(blenderToWorld);
    objects.push_back(floorMesh);

    // Ceiling
    Mesh *ceiling2 = new Mesh(
        "geometry/architecture/ceiling_2.obj", ceiling);

    ceiling2->transform(blenderToWorld);
    objects.push_back(ceiling2);

    Mesh *ceiling3 = new Mesh(
        "geometry/architecture/ceiling_3.obj", ceiling);

    ceiling3->transform(blenderToWorld);
    objects.push_back(ceiling3);

    // Window frame
    Mesh *frame = new Mesh(
        "geometry/architecture/Skylight_recessed_graphite_reveal.obj",
        aluminium);

    frame->transform(blenderToWorld);
    objects.push_back(frame);

    // Level 0 - floor extensions
    Mesh *westFloor = new Mesh(
        "geometry/architecture/Level_0_west_floor_extension.obj",
        floor);

    westFloor->transform(blenderToWorld);
    objects.push_back(westFloor);

    Mesh *northFloor = new Mesh(
        "geometry/architecture/Level_0_north_floor_extension.obj",
        floor);

    northFloor->transform(blenderToWorld);
    objects.push_back(northFloor);

    // Level 0 - walls
    Mesh *westWall = new Mesh(
        "geometry/architecture/Level_0_west.obj", wall);

    westWall->transform(blenderToWorld);
    objects.push_back(westWall);

    Mesh *eastWall = new Mesh(
        "geometry/architecture/Level_0_east.obj", wall);

    eastWall->transform(blenderToWorld);
    objects.push_back(eastWall);

    Mesh *northWall = new Mesh(
        "geometry/architecture/Level_0_north.obj", wall);

    northWall->transform(blenderToWorld);
    objects.push_back(northWall);

    Mesh *southWall = new Mesh(
        "geometry/architecture/Level_0_south.obj", wall);

    southWall->transform(blenderToWorld);
    objects.push_back(southWall);

    // Level 0 - ceiling
    Mesh *upperCeiling = new Mesh(
        "geometry/architecture/Level_0_ceiling.obj", ceiling);

    upperCeiling->transform(blenderToWorld);
    objects.push_back(upperCeiling);

    // Ceiling ribs and linear diffusers
    for (int i = 1; i <= 3; i++) {

        string ribPath =
            "geometry/architecture/Ceiling_rib_" +
            to_string(i) + ".obj";

        Mesh *rib = new Mesh(ribPath.c_str(), joint);
        rib->transform(blenderToWorld);
        objects.push_back(rib);

        string diffuserPath =
            "geometry/architecture/Inset_linear_diffuser_" +
            to_string(i) + ".obj";

        Mesh *linearDiffuser = new Mesh(
            diffuserPath.c_str(), diffuser);

        linearDiffuser->transform(blenderToWorld);
        objects.push_back(linearDiffuser);
    }

    // End bay ceiling rib
    Mesh *endRib = new Mesh(
        "geometry/architecture/Ceiling_rib_end_bay.obj",
        joint);

    endRib->transform(blenderToWorld);
    objects.push_back(endRib);

    // Vertical panel joints
    for (int i = 0; i < 3; i++) {

        string northPath =
            "geometry/architecture/North_wall_vertical_panel_joint_" +
            to_string(i) + ".obj";

        Mesh *northJoint = new Mesh(northPath.c_str(), joint);
        northJoint->transform(blenderToWorld);
        objects.push_back(northJoint);

        string westPath =
            "geometry/architecture/West_wall_vertical_panel_joint_" +
            to_string(i) + ".obj";

        Mesh *westJoint = new Mesh(westPath.c_str(), joint);
        westJoint->transform(blenderToWorld);
        objects.push_back(westJoint);
    }

    // Basement area light
    Light *fill = new Light(
        glm::vec3(1.5f, 3.5f, 1.5f),
        glm::vec3(0.94f, 0.97f, 1.0f) * 5.0f,
        glm::vec3(-0.648565f, -0.398405f, -0.648565f),
        0.9f);

    lights.push_back(fill);

    // Main optical source
    Light *spot = new Light(
        glm::vec3(-1.974368f, 5.930002f, -2.072985f),
        glm::vec3(1.254293f, 0.953817f, 0.708576f) * 40.0f,
        glm::vec3(0.0f, -1.0f, 0.0f),
        80.0f,
        0.82f);

    lights.push_back(spot);

    // Level 0 - indirect ceiling wash
    Light *ceilingWash = new Light(
        glm::vec3(-4.0f, 5.35f, -4.4f),
        glm::vec3(0.95f, 0.975f, 1.0f) * 36.6f,
        glm::vec3(-0.393479f, 0.616450f, -0.682029f),
        2.0f);

    lights.push_back(ceilingWash);

    // Level 0 - north wall wash
    Light *northWash = new Light(
        glm::vec3(-3.0f, 7.25f, -5.0f),
        glm::vec3(1.0f, 0.98f, 0.945f) * 21.4f,
        glm::vec3(-0.539513f, -0.287740f, -0.791285f),
        1.75f);

    lights.push_back(northWash);
}

int main(int argc, const char *argv[]) {

    clock_t t = clock(); // variable for keeping the time of the rendering

    int width = 960;
    int height = 540;
    float fov = 70.58884f;

    glm::vec3 cameraPosition(
        3.616589f, 2.560000f, 3.229555f);

    glm::vec3 cameraForward(
        -0.728626f, -0.103007f, -0.677122f);

    glm::vec3 cameraUp(
        -0.075455f, 0.994681f, -0.070121f);

    glm::vec3 cameraRight(
        0.680743f, 0.0f, -0.732522f);

    float shiftY = 0.008812079f;

    sceneDefinition(); // Let's define a scene

    Image image(width, height); // Create an image where we will store the result

    float alpha = glm::radians(fov);
    float s = 2.0f * tan(alpha / 2.0f) / width; // s = pixel size
    float X = -width * s / 2.0f;
    float Y = height * s / 2.0f + shiftY * width * s;

    for (int i = 0; i < width; i++)
        for (int j = 0; j < height; j++) {

            glm::vec3 origin = cameraPosition;

            float px = X + (i * s) + (0.5f * s);
            float py = Y - (j * s) - (0.5f * s);

            glm::vec3 direction =
                cameraForward +
                px * cameraRight +
                py * cameraUp;

            direction = glm::normalize(direction);

            Ray ray(origin, direction); // ray traversa

            glm::vec3 color = trace_ray(ray, 0);

            color = toneMapping(color);

            image.setPixel(i, j, color);
        }

    t = clock() - t;
    cout << "It took " << ((float)t) / CLOCKS_PER_SEC << " seconds to render the image." << endl;
    cout << "I could render at " << (float)CLOCKS_PER_SEC / ((float)t) << " frames per second." << endl;

    // Writing the final results of the rendering
    if (argc == 2) {
        image.writeImage(argv[1]);
    } else {
        image.writeImage("./result.ppm");
    }

    return 0;
}