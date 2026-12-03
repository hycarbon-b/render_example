#pragma once
#include <glm/glm.hpp>
namespace lucy {
inline const auto cameraPosition = glm::dvec3(3.616589307785034, 2.56000018119812, 3.229555368423462);
inline const auto cameraForward = glm::dvec3(-0.7286257743835449, -0.1030072271823883, -0.6771218776702881);
inline const auto cameraUp = glm::dvec3(-0.07545512169599533, 0.994680643081665, -0.07012142986059189);
inline const auto cameraRight = glm::dvec3(0.6807429790496826, 2.980232238769531e-08, -0.7325223088264465);
inline const auto target=cameraPosition+cameraForward;
inline constexpr int imageWidth=3840, imageHeight=2160;
inline constexpr double horizontalFov=1.2319781145669515, verticalFov=0.7577761873093793;
inline glm::dvec3 primaryRay(double x,double y) {double u=(x+0.5)/imageWidth,v=(y+0.5)/imageHeight; return glm::normalize(cameraForward + glm::mix(-0.7078711, 0.7078711,u)*cameraRight + glm::mix(0.4106531, -0.38570186,v)*cameraUp);}
struct Source {const char *name,*type; glm::dvec3 position,direction,linearRGB; double watts,relativePower,outerHalfAngle,blend,sizeX,sizeY;};
inline const Source sources[]={
{"Spot","SPOT",glm::dvec3(-1.974368095397949, 5.930001735687256, -2.07298469543457),glm::dvec3(0, -0.9999999403953552, 0),glm::dvec3(1.254293203353882, 0.953816831111908, 0.7085758447647095),896.0,1.0,0.5235987901687622,0.8199999928474426,0.0,0.0},
{"Area","AREA",glm::dvec3(1.5, 3.5, 1.5),glm::dvec3(-0.6485652327537537, -0.3984045088291168, -0.6485653519630432),glm::dvec3(0.9399999976158142, 0.9700000286102295, 1),105.0,0.1171875,0.0,0.0,1.7999999523162842,1.0},
{"Level 0 | indirect ceiling wash","AREA",glm::dvec3(-4, 5.349999904632568, -4.400000095367432),glm::dvec3(-0.3934786915779114, 0.616449773311615, -0.6820294260978699),glm::dvec3(0.949999988079071, 0.9750000238418579, 1),820.0,0.9151785714285714,0.0,0.0,4.0,0.25},
{"Level 0 | north wall wash","AREA",glm::dvec3(-3, 7.25, -5),glm::dvec3(-0.5395125150680542, -0.287740021944046, -0.7912850379943848),glm::dvec3(1, 0.9800000190734863, 0.9449999928474426),480.0,0.5357142857142857,0.0,0.0,3.5,0.25},
};
}
