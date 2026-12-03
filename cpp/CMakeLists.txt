cmake_minimum_required(VERSION 3.16)

project(mini_render LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# 所有配置的可执行文件都放在 build/bin，方便文档里写死运行路径。
set(_bin "${CMAKE_BINARY_DIR}/bin")
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${_bin}")
foreach(_cfg DEBUG RELEASE RELWITHDEBINFO MINSIZEREL)
  set(CMAKE_RUNTIME_OUTPUT_DIRECTORY_${_cfg} "${_bin}")
endforeach()

add_executable(mini_render src/main.cpp)

if(MSVC)
  target_compile_options(mini_render PRIVATE /W4 /permissive-)
else()
  target_compile_options(mini_render PRIVATE -Wall -Wextra -Wpedantic)
endif()
